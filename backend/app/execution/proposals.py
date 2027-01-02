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
from app.execution.schemas import (
    ExecutionError,
    ProposalInput,
    ProposalView,
    RefundReview,
    ReviewSnapshot,
)
from app.execution.sessions import require_session
from app.execution.state import lock_state
from app.guards.injection import inspect_text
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
            raise ExecutionError("ineligible", decision.summary)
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
        order_id=operation.order_id,
        revision=proposal.revision,
        status="expired" if state.phase in {"expired", "stale"} else approval.status,
        created_at=proposal.created_at,
        expires_at=proposal.expires_at,
        fingerprint=proposal.fingerprint,
        financial=FinancialBreakdown.model_validate(data["financial"]),
        policy_citations=tuple(data["policy_citations"]),
        superseded_citations=superseded_citations(data),
        conditions=tuple(data["conditions"]),
        requires_inspection=data["requires_inspection"],
        idempotency_key=idem.key,
        snapshot=proposal.payload.get("review_snapshot"),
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
    snapshot = proposal.payload.get("review_snapshot")
    live_order = db.get(Order, operation.order_id)
    if (
        facts != proposal.payload["facts"]
        or evaluation != proposal.payload["evaluation"]
        or (
            snapshot is not None
            and snapshot != review_snapshot(live_order, proposal.payload["request"]["reason"])
        )
    ):
        raise ExecutionError(
            "stale_proposal",
            "Order, amount, policy or evaluation date changed; confirm a fresh proposal",
        )


def review_snapshot(order, reason):
    return ReviewSnapshot(
        order_id=order.id,
        product_name=order.product_name,
        quantity=order.quantity,
        account_label=order.account.name,
        shipment_cancellation=reason == "chaos_recovery",
    ).model_dump(mode="json")


def review_order(db, owner, order_id, *, inspect_note=False):
    order = db.get(Order, order_id)
    conversation = db.get(Conversation, owner.conversation_id)
    if order is None or order.account_id != conversation.account_id:
        raise ExecutionError("not_found", "Order not found in this session's account", 404)
    if inspect_note and inspect_text(order.customer_notes):
        raise ExecutionError(
            "untrusted_note", "Support needs to review this order before a refund."
        )
    return order


def reusable_proposal(db, owner, operation, state, now):
    if state is None:
        raise ExecutionError("already_refunded", "This order already has a recorded refund.")
    previous = db.get(RefundProposal, state.proposal_id)
    if state.phase in {"succeeded", "recovered"}:
        raise ExecutionError("already_refunded", "This order already has a recorded refund.")
    if state.phase not in {"awaiting_approval", "stale", "expired", "rejected"} or db.get(
        SimulatedPayment, operation.id
    ):
        raise ExecutionError("operation_exists", "Check the existing refund before trying again.")
    if previous.session_id != owner.id and (
        state.phase == "awaiting_approval" and previous.expires_at > now
    ):
        raise ExecutionError("review_pending", "Another reviewer already has this refund open.")
    return previous


def superseded_citations(evaluation):
    return tuple(
        sorted(
            {
                citation
                for rule in evaluation["rules"]
                for citation in rule.get("superseded_citations", [])
            }
        )
    )


def review_reference(request, facts, evaluation):
    return fingerprint(
        {"request": request.model_dump(mode="json"), "facts": facts, "evaluation": evaluation}
    )


def check_quote(expected, request, facts, evaluation):
    if expected is not None and expected != review_reference(request, facts, evaluation):
        raise ExecutionError("quote_changed", "The refund quote changed. Check the latest amount.")


def quote_refund(runtime, db, owner, request):
    review_order(db, owner, request.order_id, inspect_note=True)
    existing = db.scalar(
        select(Operation).where(
            Operation.order_id == request.order_id,
            Operation.kind == "refund",
        )
    )
    if existing:
        reusable_proposal(db, owner, existing, db.get(ExecutionState, existing.id), runtime.now())
    facts, evaluation = evaluate_proposal(
        runtime, db, request, owner, existing.id if existing else None
    )
    return RefundReview(
        request=request,
        financial=FinancialBreakdown.model_validate(evaluation["financial"]),
        policy_citations=tuple(evaluation["policy_citations"]),
        superseded_citations=superseded_citations(evaluation),
        quote_reference=review_reference(request, facts, evaluation),
    )


def create_proposal(runtime: Runtime, session_id: str, request: ProposalInput) -> ProposalView:
    for attempt in range(2):
        try:
            with runtime.factory.begin() as db:
                owner = require_session(db, session_id, runtime.now())
                return reserve_proposal(runtime, db, owner, request)
        except ExecutionError as error:
            if error.code != "review_race" or attempt:
                raise


def reserve_proposal(runtime, db, owner, request, *, expected_quote=None):
    now = runtime.now()
    order = review_order(db, owner, request.order_id, inspect_note=expected_quote is not None)
    query = select(Operation).where(Operation.order_id == order.id, Operation.kind == "refund")
    existing = db.scalar(query)
    if existing:
        # Use the same checkpoint row lock as approve and execute.
        state = lock_state(db, existing.id) if db.get(ExecutionState, existing.id) else None
        db.refresh(existing)
    else:
        # Serialize races for the first reservation. Do not acquire a checkpoint
        # lock here if another request created it while we waited on the order.
        db.execute(update(Order).where(Order.id == order.id).values(id=order.id))
        if db.scalar(query):
            raise ExecutionError(
                "review_race", "The refund review changed. Check the latest quote."
            )
        state = None
    if existing:
        previous = reusable_proposal(db, owner, existing, state, now)
        if (
            previous.session_id == owner.id
            and state.phase == "awaiting_approval"
            and previous.expires_at > now
            and previous.payload["request"] == request.model_dump(mode="json")
        ):
            try:
                revalidate(runtime, db, existing, state, previous)
            except ExecutionError:
                pass
            else:
                check_quote(
                    expected_quote,
                    request,
                    previous.payload["facts"],
                    previous.payload["evaluation"],
                )
                return proposal_view(db, existing, state, previous)
        operation = existing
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
    check_quote(expected_quote, request, facts, evaluation)
    if existing:
        operation.conversation_id = owner.conversation_id
    if not existing:
        db.add(operation)
        db.flush()
    proposal_id = f"PR-{uuid4().hex}"
    expires = now + timedelta(minutes=15)
    payload = {
        "operation_id": operation.id,
        "proposal_id": proposal_id,
        "session_id": owner.id,
        "conversation_id": owner.conversation_id,
        "revision": revision,
        "created_at": now.isoformat(),
        "expires_at": expires.isoformat(),
        "request": request.model_dump(mode="json"),
        "facts": facts,
        "evaluation": evaluation,
        "review_snapshot": review_snapshot(order, request.reason),
        "chaos_profile": owner.chaos_profile if owner.chaos_enabled else "off",
    }
    proposal = RefundProposal(
        id=proposal_id,
        operation_id=operation.id,
        session_id=owner.id,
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
