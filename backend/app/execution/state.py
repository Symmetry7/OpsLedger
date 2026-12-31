from sqlalchemy import select, update

from app.execution.models import ExecutionState, RefundProposal
from app.execution.schemas import ExecutionError
from app.execution.sessions import require_session
from app.models import Operation
from app.observability.events import emit

TERMINAL = {
    "succeeded",
    "recovered",
    "compensated",
    "failed",
    "escalated",
    "rejected",
    "expired",
    "stale",
}
TRANSITIONS = {
    "awaiting_approval": {"approved", "rejected", "expired", "stale"},
    "approved": {"validating", "expired", "stale"},
    "validating": {"validated", "reconciling", "failed", "escalated", "stale", "expired"},
    "validated": {
        "cancelled",
        "payment_pending",
        "reconciling",
        "failed",
        "escalated",
        "stale",
        "expired",
    },
    "cancelled": {"payment_pending", "reconciling", "compensated", "escalated"},
    "payment_pending": {
        "reconciling",
        "succeeded",
        "recovered",
        "failed",
        "compensated",
        "escalated",
    },
    "reconciling": {"payment_pending", "recovered", "failed", "compensated", "escalated"},
}


def transition(db, operation, state, target, now, **details):
    if target == state.phase:
        return
    if target not in TRANSITIONS.get(state.phase, set()):
        raise ExecutionError("invalid_transition", f"Invalid transition {state.phase} to {target}")
    prior = state.phase
    state.phase = target
    operation.status = (
        "succeeded"
        if target in {"succeeded", "recovered"}
        else "escalated"
        if target == "escalated"
        else "failed"
        if target in TERMINAL
        else "pending_approval"
        if target in {"awaiting_approval", "approved"}
        else "running"
    )
    operation.updated_at = now
    emit(db, operation, "operation.transition", now, prior=prior, target=target, **details)


def owned_operation(db, session_id, operation_id, now):
    owner = require_session(db, session_id, now)
    operation = db.get(Operation, operation_id)
    state = db.get(ExecutionState, operation_id)
    if operation is None or state is None or operation.conversation_id != owner.conversation_id:
        raise ExecutionError("not_found", "Operation not found in this session", 404)
    proposal = db.get(RefundProposal, state.proposal_id)
    if proposal.session_id != session_id:
        raise ExecutionError("not_found", "Operation not found in this session", 404)
    return operation, state, proposal


def lock_state(db, operation_id):
    # A DB row write obtains a cross-process lock on SQLite and PostgreSQL.
    db.execute(
        update(ExecutionState)
        .where(ExecutionState.operation_id == operation_id)
        .values(
            operation_id=operation_id,
        )
    )
    return db.scalar(
        select(ExecutionState)
        .where(
            ExecutionState.operation_id == operation_id,
        )
        .execution_options(populate_existing=True)
    )


def fenced(db, operation_id, token, now):
    state = lock_state(db, operation_id)
    if (
        state is None
        or state.lease_token != token
        or state.lease_until <= now
        or state.phase in TERMINAL
    ):
        raise ExecutionError("lease_lost", "Execution claim is no longer valid")
    return db.get(Operation, operation_id), state, db.get(RefundProposal, state.proposal_id)
