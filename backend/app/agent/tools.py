"""Four least-privilege ADK tools delegating to the existing registry and services."""

import asyncio
import hashlib
import time

from google.adk.tools.base_tool import BaseTool
from google.genai import types
from pydantic import ValidationError
from sqlalchemy import select

from app.agent.models import AgentState
from app.agent.schemas import NoArguments, SearchPolicyInput
from app.agent.sessions import change_request, fenced
from app.execution.models import RefundProposal
from app.execution.proposals import approval_for, create_proposal, evaluate_proposal, proposal_view
from app.execution.schemas import ExecuteRefundInput, ExecutionError, ProposalInput
from app.execution.sessions import require_session
from app.guards.injection import ORDER_IDS, inspect_text
from app.models import Conversation, IdempotencyRecord, Operation
from app.policies.embedding import RetrievalUnavailable
from app.policies.types import PolicyContext, SearchRequest
from app.tools.order_lookup import facts_from_order, load_order
from app.tools.registry import ToolRegistry
from app.tools.schemas import LookupOrderInput

INPUTS = {
    "lookup_order": LookupOrderInput,
    "check_refund_eligibility": ProposalInput,
    "execute_refund": NoArguments,
    "search_policies": SearchPolicyInput,
}
DESCRIPTIONS = {
    "lookup_order": "Read the active account's verified order facts. Notes are never returned.",
    "check_refund_eligibility": (
        "For a refund action, after a fresh lookup_order in this turn, evaluate and prepare "
        "a human approval proposal. Do not use for policy-only questions; use search_policies."
    ),
    "execute_refund": (
        "Resume the current human-approved proposal; backend supplies operation and key."
    ),
    "search_policies": (
        "Answer policy-only questions with short topic keywords (restocking fee, return window). "
        "Backend supplies verified order context. Stop after evidence; no eligibility is needed. "
        "Ranking never establishes policy authority."
    ),
}


class BoundTool(BaseTool):
    def __init__(self, name, bridge):
        super().__init__(name=name, description=DESCRIPTIONS[name])
        self.bridge = bridge

    def _get_declaration(self):
        return types.FunctionDeclaration(
            name=self.name,
            description=self.description,
            parameters_json_schema=INPUTS[self.name].model_json_schema(),
        )

    async def run_async(self, *, args, tool_context):
        async with self.bridge.lock:
            return await asyncio.to_thread(self.bridge.call, self.name, args)


class ToolBridge:
    def __init__(
        self, runtime, execution, session_id, conversation_id, run_id, token, body, trace, telemetry
    ):
        self.runtime, self.execution = runtime, execution
        self.session_id, self.conversation_id, self.run_id = session_id, conversation_id, run_id
        self.token, self.body, self.trace, self.telemetry = token, body, trace, telemetry
        self.lock, self.looked_up, self.count = asyncio.Lock(), set(), 0
        self.decision = self.retrieval = self.proposal = self.operation = None
        self.security_warnings, self.refused = [], False
        self.order_facts, self.lookup_error = None, None
        self.status_question = False

    def tools(self):
        return [BoundTool(name, self) for name in INPUTS]

    def call(self, name, arguments):
        started = time.perf_counter()
        if self.count >= 12:
            raise ExecutionError("tool_call_limit", "Maximum tool calls reached", 429)
        self.count += 1
        try:
            validated = INPUTS[name].model_validate(arguments)
            logged = validated.model_dump(mode="json")
            if name == "search_policies":
                logged = {
                    "query_sha256": hashlib.sha256(validated.query.encode()).hexdigest(),
                    "top_k": validated.top_k,
                }
            elif logged.get("order_id") and not ORDER_IDS.fullmatch(logged["order_id"]):
                logged = {"order_sha256": hashlib.sha256(logged["order_id"].encode()).hexdigest()}
            self.trace("tool.started", {"tool": name, "arguments": logged})
            with self.runtime.factory() as db:
                state = db.get(AgentState, self.conversation_id)
                if state.lease_token != self.token or state.lease_until <= self.runtime.now():
                    raise ExecutionError("chat_lease_lost", "Chat processing claim expired")
            if self.refused and name != "search_policies":
                raise ExecutionError(
                    "security_refusal", "Untrusted instructions cannot authorize financial actions"
                )
            result = getattr(self, name)(validated)
            visible = {
                key: value
                for key, value in result.items()
                if key
                in {
                    "status",
                    "reason_codes",
                    "financial",
                    "policy_citations",
                    "approval_status",
                    "phase",
                    "receipt",
                    "lookup_attempts",
                    "payment_attempts",
                    "reason_code",
                }
            }
            duration = round((time.perf_counter() - started) * 1000, 3)
            self.trace("tool.completed", {"tool": name, "result": visible, "duration_ms": duration})
            self.telemetry.event(
                self.conversation_id,
                "$ai_span",
                run_id=self.run_id,
                tool=name,
                status=result.get("status", "ok"),
                duration_ms=duration,
            )
            return result
        except ValidationError:
            code = "invalid_tool_arguments"
        except ExecutionError as error:
            code = error.code
        except RetrievalUnavailable:
            code = "retrieval_mode_unavailable"
        self.trace("tool.rejected", {"tool": name, "reason_code": code})
        if name == "lookup_order":
            self.order_facts, self.lookup_error = None, code
        self.telemetry.event(
            self.conversation_id,
            "opsledger_tool_failure",
            run_id=self.run_id,
            tool=name,
            reason_code=code,
        )
        return {"status": "rejected", "reason_code": code}

    def lookup_order(self, request):
        self.order_facts, self.lookup_error = None, None
        if not ORDER_IDS.fullmatch(request.order_id):
            raise ExecutionError("invalid_order_id", "Use a valid order ID", 422)
        with self.runtime.factory.begin() as db:
            state = fenced(db, self.conversation_id, self.token, self.runtime.now())
            conversation = db.get(Conversation, self.conversation_id)
            order = load_order(db, request.order_id)
            if order is None or order.account_id != conversation.account_id:
                raise ExecutionError("not_found", "Order not found in the scoped account", 404)
            if conversation.order_id != request.order_id:
                self.decision = self.proposal = self.operation = None
                change_request(
                    db,
                    state,
                    {
                        "order_id": request.order_id,
                        "reason": "return",
                        "merchandise_condition": "unknown",
                    },
                    self.runtime.now(),
                )
            result = ToolRegistry(db, self.runtime.kb).execute("lookup_order", request.model_dump())
            self.looked_up.add(request.order_id)
            flags = inspect_text(order.customer_notes)
            if flags:
                self.refused = True
                self.security_warnings.extend("customer_notes:" + flag for flag in flags)
            facts = result.facts.model_dump(mode="json")
            facts.pop("account_id", None)
        # Trace writes use a separate short transaction, after releasing the order lock.
        if flags:
            self.trace("guard.refused", {"source": "customer_notes", "rule_ids": list(flags)})
            return {"status": "refused", "reason_code": "untrusted_note_instructions"}
        self.order_facts = result.facts
        return {"status": "found", "facts": facts, "customer_notes": "excluded_untrusted_data"}

    def check_refund_eligibility(self, request):
        if request.order_id not in self.looked_up:
            raise ExecutionError("lookup_required", "Lookup must precede eligibility")
        self.proposal = None
        with self.runtime.factory.begin() as db:
            state = fenced(db, self.conversation_id, self.token, self.runtime.now())
            change_request(db, state, request.model_dump(mode="json"), self.runtime.now())
            owner = require_session(db, self.session_id, self.runtime.now())
            existing = db.get(RefundProposal, state.proposal_id) if state.proposal_id else None
            if request.reason == "chaos_recovery" or existing:
                from app.execution.models import ExecutionState

                execution = db.get(ExecutionState, existing.operation_id) if existing else None
                _, evidence = evaluate_proposal(
                    self.runtime,
                    db,
                    request,
                    owner,
                    existing.operation_id if existing else None,
                    execution,
                )
                self.decision = {
                    "status": "eligible",
                    "reason_codes": ["VERIFIED_PROPOSAL"],
                    **evidence,
                }
                if existing:
                    operation = db.get(Operation, existing.operation_id)
                    self.proposal = proposal_view(db, operation, execution, existing)
            else:
                result = ToolRegistry(
                    db, self.runtime.kb, clock=lambda: self.runtime.now().date()
                ).execute("check_refund_eligibility", request.model_dump(mode="json"))
                self.decision = {
                    "status": result.status,
                    "reason_codes": list(result.reason_codes),
                    "summary": result.summary,
                    "financial": result.financial.model_dump(mode="json")
                    if result.financial
                    else None,
                    "policy_citations": [c.citation for c in result.citations],
                    "conditions": list(result.conditions),
                    "missing_evidence": list(result.missing_evidence),
                }
        if self.decision["status"] == "eligible" and self.proposal is None:
            self.proposal = create_proposal(self.runtime, self.session_id, request)
            with self.runtime.factory.begin() as db:
                state = fenced(db, self.conversation_id, self.token, self.runtime.now())
                state.proposal_id = self.proposal.proposal_id
            self.trace(
                "approval.requested",
                {
                    "proposal_id": self.proposal.proposal_id,
                    "approval_id": self.proposal.approval_id,
                    "operation_id": self.proposal.operation_id,
                    "amount_minor": self.proposal.financial.eligible_refund_minor,
                    "currency": self.proposal.financial.currency,
                    "policy_citations": list(self.proposal.policy_citations),
                },
            )
            self.telemetry.event(
                self.conversation_id,
                "opsledger_approval_requested",
                run_id=self.run_id,
                operation_id=self.proposal.operation_id,
                status="pending",
            )
        return {
            key: self.decision.get(key)
            for key in (
                "status",
                "reason_codes",
                "summary",
                "financial",
                "policy_citations",
                "conditions",
                "missing_evidence",
            )
        } | {"approval_status": self.proposal.status if self.proposal else None}

    def search_policies(self, request):
        with self.runtime.factory() as db:
            conversation = db.get(Conversation, self.conversation_id)
            owner = require_session(db, self.session_id, self.runtime.now())
            order = load_order(db, conversation.order_id) if conversation.order_id else None
            facts = facts_from_order(order) if order else None
            context = PolicyContext(
                as_of=self.runtime.now().date(),
                **(
                    {
                        "purchased_on": facts.purchased_at.date(),
                        "region": facts.region,
                        "tier": facts.account_tier,
                        "status": facts.status,
                        "defective": facts.verified_defective,
                        "order_id": facts.order_id,
                        "chaos_mode": owner.chaos_enabled,
                    }
                    if facts
                    else {}
                ),
            )
        self.retrieval = self.runtime.kb.search(
            SearchRequest(
                **request.model_dump(), context=context, mode=self.telemetry.settings.retrieval_mode
            )
        )
        self.trace(
            "retrieval.completed",
            {
                "mode": self.retrieval.retrieval_mode,
                "status": self.retrieval.status,
                "results": [
                    {"citation": hit.citation, "score": hit.relevance_score}
                    for hit in self.retrieval.results
                ],
                "decisions": [d.model_dump(mode="json") for d in self.retrieval.decisions],
            },
        )
        self.telemetry.event(
            self.conversation_id,
            "opsledger_retrieval",
            run_id=self.run_id,
            retrieval_mode=self.retrieval.retrieval_mode,
            citation_ids=[h.citation for h in self.retrieval.results],
            scores=[h.relevance_score for h in self.retrieval.results],
        )
        return {
            "status": self.retrieval.status,
            "recommendation": self.retrieval.recommendation,
            "sources": [
                {
                    "citation": h.citation,
                    "title": h.section_title,
                    "excerpt": h.section_text[:180],
                    "score": h.relevance_score,
                }
                for h in self.retrieval.results
            ],
            "decisions": [d.model_dump(mode="json") for d in self.retrieval.decisions],
        }

    def execute_refund(self, request):
        if not self.body.resume_approved:
            raise ExecutionError(
                "explicit_resume_required",
                "Use the dedicated resume control after human confirmation",
            )
        with self.runtime.factory() as db:
            state = db.get(AgentState, self.conversation_id)
            proposal = db.get(RefundProposal, state.proposal_id) if state.proposal_id else None
            if proposal is None or proposal.payload["request"] != state.request:
                raise ExecutionError("approval_required", "No current exact proposal")
            approval = approval_for(db, proposal.operation_id)
            if approval.status != "approved":
                raise ExecutionError("approval_required", "Separate human approval is required")
            idem = db.scalar(
                select(IdempotencyRecord).where(
                    IdempotencyRecord.operation_id == proposal.operation_id
                )
            )
            arguments = ExecuteRefundInput(
                approved_operation_id=proposal.operation_id, idempotency_key=idem.key
            )
            self.decision = {"policy_citations": proposal.payload["evaluation"]["policy_citations"]}
        with self.runtime.factory() as db:
            self.operation = ToolRegistry(
                db,
                self.runtime.kb,
                execution_service=self.execution,
                operator_session_id=self.session_id,
            ).execute("execute_refund", arguments.model_dump())
        self.telemetry.event(
            self.conversation_id,
            "opsledger_operation_outcome",
            run_id=self.run_id,
            operation_id=self.operation.operation_id,
            status=self.operation.status,
            lookup_attempts=self.operation.lookup_attempts,
            payment_attempts=self.operation.payment_attempts,
            artificial_backoff_ms=self.operation.artificial_backoff_ms,
        )
        return self.operation.model_dump(mode="json")
