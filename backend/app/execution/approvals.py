"""Separate human decisions over the current immutable proposal revision."""

from sqlalchemy import update

from app.execution.proposals import proposal_view, revalidate, validate_binding
from app.execution.runtime import Runtime
from app.execution.schemas import ApprovalInput, ExecutionError, ProposalView, RejectInput
from app.execution.state import lock_state, owned_operation, transition
from app.models import PendingApproval
from app.observability.events import emit


def decide(
    runtime: Runtime,
    session_id: str,
    approval_id: str,
    request: ApprovalInput | RejectInput,
    *,
    approve: bool,
) -> ProposalView:
    now = runtime.now()
    error = None
    with runtime.factory.begin() as db:
        approval = db.get(PendingApproval, approval_id)
        if approval is None:
            raise ExecutionError("not_found", "Approval not found", 404)
        lock_state(db, approval.operation_id)
        db.refresh(approval)
        operation, state, proposal = owned_operation(db, session_id, approval.operation_id, now)
        if not request.confirmed or proposal.id != request.proposal_id:
            raise ExecutionError(
                "confirmation_mismatch", "Explicit confirmation of the current proposal is required"
            )
        validate_binding(db, operation, state, proposal)
        if approval.status == "approved" and approve:
            if proposal.expires_at <= now:
                raise ExecutionError("approval_expired", "Approval is expired")
            return proposal_view(db, operation, state, proposal)
        if approval.status != "pending":
            raise ExecutionError("approval_not_pending", "Approval is not pending")
        if proposal.expires_at <= now:
            approval.status = "expired"
            transition(db, operation, state, "expired", now)
            error = ExecutionError(
                "approval_expired", "Proposal expired; create and confirm a fresh proposal"
            )
        else:
            try:
                if approve:
                    revalidate(runtime, db, operation, state, proposal)
            except ExecutionError as exc:
                transition(db, operation, state, "stale", now)
                approval.status = "expired"
                error = ExecutionError("stale_proposal", str(exc))
            if error is None:
                if approve and proposal.payload["evaluation"]["requires_inspection"]:
                    if not isinstance(request, ApprovalInput) or not request.inspection_confirmed:
                        raise ExecutionError(
                            "inspection_required", "Human must confirm unused-item inspection"
                        )
                changed = db.execute(
                    update(PendingApproval)
                    .where(
                        PendingApproval.id == approval_id,
                        PendingApproval.status == "pending",
                        PendingApproval.expires_at > now,
                    )
                    .values(
                        status="approved" if approve else "rejected",
                        decided_at=now,
                        decided_by=session_id,
                    )
                )
                if changed.rowcount != 1:
                    raise ExecutionError("approval_race", "Approval was already decided")
                transition(db, operation, state, "approved" if approve else "rejected", now)
                emit(
                    db,
                    operation,
                    "approval.approved" if approve else "approval.rejected",
                    now,
                    proposal_id=proposal.id,
                    inspection_confirmed=getattr(request, "inspection_confirmed", False),
                )
        db.flush()
        view = proposal_view(db, operation, state, proposal)
    if error:
        raise error
    return view
