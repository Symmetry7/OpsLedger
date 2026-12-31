import json
import secrets
from datetime import UTC, timedelta
from uuid import uuid4

from pydantic import ValidationError
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.execution.idempotency import fingerprint
from app.execution.models import ExecutionState, OperatorSession, RefundProposal, SimulatedPayment
from app.execution.runtime import Runtime
from app.execution.schemas import ExecutionError, ProposalInput, ProposalView
from app.execution.sessions import require_session
from app.execution.state import owned_operation
from app.models import Conversation, IdempotencyRecord, Operation, Order, PendingApproval
from app.observability.events import emit
from app.policies.types import PolicyContext
from app.tools.eligibility import evaluate_eligibility
from app.tools.order_lookup import facts_from_order, load_order
from app.tools.schemas import EligibilityInput, FinancialBreakdown, OrderFacts


def evaluate_proposal(runtime, db, request, owner, operation_id=None, state=None):
    now = runtime.now()
    order = load_order(db, request.order_id)
    conversation = db.get(Conversation, owner.conversation_id)
    if order is None or order.account_id != conversation.account_id:
        raise ExecutionError("not_found", "Order not found in this session's account", 404)
    facts = facts_from_order(order)
    facts = facts.model_copy(
        update={"operations": tuple(o for o in facts.operations if o.operation_id != operation_id)}
    )
    current_facts = facts.model_dump(mode="json")
    if state and state.shipment_snapshot:
        if current_facts != state.shipment_snapshot["after"]:
            raise ExecutionError("stale_proposal", "Verified order changed after cancellation")
        # Only our exact, durably recorded cancellation may be projected back for policy review.
        facts = OrderFacts.model_validate_json(json.dumps(state.shipment_snapshot["before"]))
    day = now.astimezone(UTC).date()
    if request.reason == "chaos_recovery":
        if facts.purchased_at > now or facts.currency not in {"INR", "USD", "EUR"}:
            raise ExecutionError("ineligible", "Recovery facts are outside the supported contract")
        try:
            context = PolicyContext(
                as_of=day,
                purchased_on=facts.purchased_at.astimezone(UTC).date(),
                region=facts.region,
                tier=facts.account_tier,
                status=facts.status,
                defective=facts.verified_defective,
                order_id=facts.order_id,
                chaos_mode=owner.chaos_enabled if state is None else state.chaos_profile != "off",
            )
        except ValidationError:
            raise ExecutionError("ineligible", "Unsupported verified recovery context") from None
        keys = (
            "recovery_refund_allowed",
            "recovery_fee_bps",
            "refund_once",
            "approval_required",
            "rounding_mode",
        )
        rules = tuple(runtime.kb.resolver.resolve(key, context) for key in keys)
        if (
            any(d.status != "resolved" for d in rules)
            or tuple(d.value for d in rules) != (True, 0, True, True, "floor_net_minor_units")
            or facts.refunds
            or facts.operations
            or order.chaos_scenario is None
            or not facts.shipments
            or any(
                s.status != "in_transit"
                or s.shipped_at is None
                or s.delivered_at is not None
                or s.cancelled_at is not None
                or s.shipped_at < facts.purchased_at
                or s.shipped_at > now
                for s in facts.shipments
            )
        ):
            raise ExecutionError(
                "ineligible", "Fixed-fixture recovery authority or evidence is missing"
            )
        financial = FinancialBreakdown(
            original_amount_minor=facts.total_minor,
            restocking_rate_bps=rules[1].value,
            restocking_fee_minor=0,
            eligible_refund_minor=facts.total_minor,
            currency=facts.currency,
        )
        conditions = (
            "Human approves shipment cancellation and the exact cash refund together.",
            "Confirmed no-refund failures may restore the shipment; unknown outcomes escalate.",
        )
        requires_inspection = False
        citations = tuple(sorted({c for d in rules for c in d.citations}))
    else:
        decision = evaluate_eligibility(
            EligibilityInput(
                order_id=request.order_id,
                reason=request.reason,
                merchandise_condition=request.merchandise_condition,
                requested_on=day,
            ),
            facts,
            runtime.kb,
            today=day,
        )
        if decision.status != "eligible":
            raise ExecutionError(
                "ineligible", f"Refund proposal denied: {decision.reason_codes[0]}"
            )
        financial, conditions, rules = (
            decision.financial,
            decision.conditions,
            decision.applied_rules,
        )
        requires_inspection = decision.reason_codes == ("ELIGIBLE_RETURN",)
        citations = tuple(c.citation for c in decision.citations)
    source_map = {
        c.citation: c.model_dump(mode="json") for c in runtime.kb.chunks if c.citation in citations
    }
    evaluation = {
        "evaluated_on": day.isoformat(),
        "financial": financial.model_dump(mode="json"),
        "conditions": list(conditions),
        "requires_inspection": requires_inspection,
        "policy_citations": list(citations),
        "rules": [r.model_dump(mode="json") for r in rules],
        "policy_digest": fingerprint(source_map),
    }
    return facts.model_dump(mode="json"), evaluation


def approval_for(db, operation_id):
    return db.scalar(select(PendingApproval).where(PendingApproval.operation_id == operation_id))


def proposal_view(db, operation, state, proposal):
    approval = approval_for(db, operation.id)
    idem = db.scalar(
        select(IdempotencyRecord).where(IdempotencyRecord.operation_id == operation.id)
    )
    data = proposal.payload["evaluation"]
    return ProposalView(
        proposal_id=proposal.id,
        operation_id=operation.id,
        approval_id=approval.id,
        conversation_id=operation.conversation_id,
        revision=proposal.revision,
        status=approval.status,
        created_at=proposal.created_at,
        expires_at=proposal.expires_at,
        fingerprint=proposal.fingerprint,
        financial=FinancialBreakdown.model_validate(data["financial"]),
        policy_citations=tuple(data["policy_citations"]),
        conditions=tuple(data["conditions"]),
        requires_inspection=data["requires_inspection"],
        idempotency_key=idem.key,
        chaos_profile=state.chaos_profile,
    )


def validate_binding(db, operation, state, proposal):
    approval = approval_for(db, operation.id)
    idem = db.scalar(
        select(IdempotencyRecord).where(IdempotencyRecord.operation_id == operation.id)
    )
    data = proposal.payload
    if (
        fingerprint(data) != proposal.fingerprint
        or data["operation_id"] != operation.id
        or data["conversation_id"] != operation.conversation_id
        or data["proposal_id"] != proposal.id
        or data["session_id"] != proposal.session_id
        or data["revision"] != proposal.revision
        or data["expires_at"] != proposal.expires_at.isoformat()
        or data["created_at"] != proposal.created_at.isoformat()
        or approval is None
        or idem is None
        or approval.policy_reference != f"proposal:{proposal.id}:{proposal.fingerprint}"
        or approval.proposed_amount_minor
        != data["evaluation"]["financial"]["eligible_refund_minor"]
        or approval.currency != data["evaluation"]["financial"]["currency"]
        or approval.expires_at != proposal.expires_at
        or idem.request_fingerprint != proposal.fingerprint
        or state.proposal_id != proposal.id
        or data["chaos_profile"] != state.chaos_profile
        or (approval.status == "approved" and approval.decided_by != proposal.session_id)
        or (
            approval.status == "approved"
            and (
                approval.decided_at is None
                or approval.decided_at < approval.created_at
                or approval.decided_at >= approval.expires_at
            )
        )
    ):
        raise ExecutionError("proposal_integrity", "Proposal or approval binding is invalid")
    return approval, idem


def revalidate(
    runtime: Runtime,
    db: Session,
    operation: Operation,
    state: ExecutionState,
    proposal: RefundProposal,
) -> None:
    validate_binding(db, operation, state, proposal)
    owner = db.get(OperatorSession, proposal.session_id)
    facts, evaluation = evaluate_proposal(
        runtime,
        db,
        ProposalInput.model_validate(proposal.payload["request"]),
        owner,
        operation.id,
        state,
    )
    if facts != proposal.payload["facts"] or evaluation != proposal.payload["evaluation"]:
        raise ExecutionError(
            "stale_proposal",
            "Order, amount, policy or evaluation date changed; confirm a fresh proposal",
        )


def create_proposal(runtime: Runtime, session_id: str, request: ProposalInput) -> ProposalView:
    now = runtime.now()
    with runtime.factory.begin() as db:
        owner = require_session(db, session_id, now)
        # Serialize proposal reservations on the order, with DB uniqueness as the final guard.
        db.execute(update(Order).where(Order.id == request.order_id).values(id=request.order_id))
        existing = db.scalar(select(Operation).where(Operation.order_id == request.order_id))
        state = db.get(ExecutionState, existing.id) if existing else None
        if existing:
            if state is None:
                raise ExecutionError(
                    "ineligible", "Order already has a historical refund operation"
                )
            operation, state, previous = owned_operation(db, session_id, existing.id, now)
            if state.phase == "awaiting_approval" and previous.expires_at > now:
                try:
                    revalidate(runtime, db, operation, state, previous)
                except ExecutionError:
                    pass  # A new immutable revision requires a new human decision and key.
                else:
                    if previous.payload["request"] == request.model_dump(mode="json"):
                        return proposal_view(db, operation, state, previous)
            if state.phase not in {"awaiting_approval", "stale", "expired", "rejected"} or db.get(
                SimulatedPayment, operation.id
            ):
                raise ExecutionError("operation_exists", "Resume or review the existing operation")
            revision = previous.revision + 1
        else:
            operation = Operation(
                id=f"OP-{uuid4().hex}",
                order_id=request.order_id,
                conversation_id=owner.conversation_id,
                kind="refund",
                status="pending_approval",
                attempt_count=0,
                created_at=now,
                updated_at=now,
            )
            revision = 1
        facts, evaluation = evaluate_proposal(runtime, db, request, owner, operation.id)
        if not existing:
            db.add(operation)
            db.flush()
        proposal_id = f"PR-{uuid4().hex}"
        expires = now + timedelta(minutes=15)
        payload = {
            "operation_id": operation.id,
            "proposal_id": proposal_id,
            "session_id": session_id,
            "conversation_id": owner.conversation_id,
            "revision": revision,
            "created_at": now.isoformat(),
            "expires_at": expires.isoformat(),
            "request": request.model_dump(mode="json"),
            "facts": facts,
            "evaluation": evaluation,
            "chaos_profile": owner.chaos_profile if owner.chaos_enabled else "off",
        }
        proposal = RefundProposal(
            id=proposal_id,
            operation_id=operation.id,
            session_id=session_id,
            revision=revision,
            payload=payload,
            fingerprint=fingerprint(payload),
            created_at=now,
            expires_at=expires,
        )
        db.add(proposal)
        db.flush()
        if state is None:
            state = ExecutionState(operation_id=operation.id, proposal_id=proposal.id)
            db.add(state)
            approval = PendingApproval(id=f"AP-{uuid4().hex}", operation_id=operation.id)
            db.add(approval)
            idem = IdempotencyRecord(operation_id=operation.id)
            db.add(idem)
        else:
            approval = approval_for(db, operation.id)
            idem = db.scalar(
                select(IdempotencyRecord).where(IdempotencyRecord.operation_id == operation.id)
            )
        state.proposal_id, state.phase = proposal.id, "awaiting_approval"
        state.chaos_profile = owner.chaos_profile if owner.chaos_enabled else "off"
        state.lease_token = state.lease_until = state.deadline_at = None
        operation.status, operation.last_error_code = "pending_approval", None
        approval.proposed_amount_minor = evaluation["financial"]["eligible_refund_minor"]
        approval.currency = evaluation["financial"]["currency"]
        approval.policy_reference = f"proposal:{proposal.id}:{proposal.fingerprint}"
        approval.status, approval.created_at, approval.expires_at = "pending", now, expires
        approval.decided_at = approval.decided_by = None
        idem.key, idem.request_fingerprint = secrets.token_urlsafe(32), proposal.fingerprint
        idem.status, idem.response_snapshot, idem.created_at = "reserved", None, now
        emit(
            db,
            operation,
            "proposal.created",
            now,
            proposal_id=proposal.id,
            revision=revision,
            fingerprint=proposal.fingerprint,
            amount_minor=approval.proposed_amount_minor,
            currency=approval.currency,
            policy_citations=evaluation["policy_citations"],
            rules=evaluation["rules"],
            chaos_profile=state.chaos_profile,
        )
        db.flush()
        return proposal_view(db, operation, state, proposal)
