import json
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Request
from sqlalchemy import select

from app.execution.approvals import decide
from app.execution.models import OperatorSession
from app.execution.proposals import approval_for, create_proposal, proposal_view, validate_binding
from app.execution.schemas import (
    ApprovalInput,
    ChaosInput,
    ExecuteRefundInput,
    ExecutionError,
    ExecutionResult,
    OperationView,
    ProposalInput,
    ProposalView,
    RejectInput,
    ResumeInput,
    SessionCredentials,
    SessionInput,
    SessionView,
    SupportOrderInput,
    TraceEvent,
    TraceView,
)
from app.execution.sessions import authenticate, create_session, scope_support_session, session_view
from app.execution.state import TERMINAL, owned_operation
from app.models import AuditEvent, Conversation, IdempotencyRecord, PendingApproval
from app.tools.registry import ToolRegistry

router = APIRouter(prefix="/api", tags=["execution"])


def service(request: Request):
    return request.app.state.execution_service


def observe(request: Request, result, event):
    """Post-commit metadata only; financial decisions never depend on telemetry."""
    request.app.state.telemetry.event(
        result.conversation_id,
        event,
        operation_id=result.operation_id,
        status=result.status,
    )
    return result


def owner(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
) -> str:
    token = (
        authorization.removeprefix("Bearer ")
        if authorization and authorization.startswith("Bearer ")
        else ""
    )
    return authenticate(service(request).runtime, token)


def human(
    request: Request,
    authorization: Annotated[str | None, Header()] = None,
    x_human_approval_token: Annotated[str | None, Header()] = None,
) -> str:
    if not x_human_approval_token:
        raise ExecutionError(
            "human_confirmation_required", "Separate human capability required", 403
        )
    token = (
        authorization.removeprefix("Bearer ")
        if authorization and authorization.startswith("Bearer ")
        else ""
    )
    return authenticate(service(request).runtime, token, x_human_approval_token)


Owner = Annotated[str, Depends(owner)]
Human = Annotated[str, Depends(human)]


@router.post("/sessions", response_model=SessionCredentials, status_code=201)
def new_session(body: SessionInput, request: Request):
    return create_session(service(request).runtime, body.account_id)


@router.post("/sessions/support", response_model=SessionCredentials, status_code=201)
def new_support_session(request: Request):
    return create_session(service(request).runtime, None)


@router.post("/sessions/support/order", response_model=SessionView)
def select_support_order(body: SupportOrderInput, request: Request, session_id: Owner):
    return scope_support_session(service(request).runtime, session_id, body.order_id)


@router.get("/sessions/current", response_model=SessionView)
def current_session(request: Request, session_id: Owner):
    with service(request).runtime.factory() as db:
        row = db.get(OperatorSession, session_id)
        return session_view(row, db.get(Conversation, row.conversation_id).account_id)


@router.put("/sessions/chaos", response_model=SessionView)
def configure_chaos(body: ChaosInput, request: Request, session_id: Human):
    if not body.confirmed:
        raise ExecutionError("confirmation_required", "Confirm the session Chaos setting")
    with service(request).runtime.factory.begin() as db:
        row = db.get(OperatorSession, session_id)
        row.chaos_enabled, row.chaos_profile = body.enabled, body.profile
        return session_view(row, db.get(Conversation, row.conversation_id).account_id)


@router.post("/refund-proposals", response_model=ProposalView, status_code=201)
def propose(body: ProposalInput, request: Request, session_id: Owner):
    return create_proposal(service(request).runtime, session_id, body)


@router.get("/approvals/{approval_id}", response_model=ProposalView)
def get_approval(approval_id: str, request: Request, session_id: Owner):
    runtime = service(request).runtime
    with runtime.factory() as db:
        approval = db.get(PendingApproval, approval_id)
        if approval is None:
            raise ExecutionError("not_found", "Approval not found", 404)
        operation, state, proposal = owned_operation(
            db, session_id, approval.operation_id, runtime.now()
        )
        return proposal_view(db, operation, state, proposal)


@router.post("/approvals/{approval_id}/approve", response_model=ProposalView)
def approve(approval_id: str, body: ApprovalInput, request: Request, session_id: Human):
    result = decide(service(request).runtime, session_id, approval_id, body, approve=True)
    return observe(request, result, "opsledger_human_approved")


@router.post("/approvals/{approval_id}/reject", response_model=ProposalView)
def reject(approval_id: str, body: RejectInput, request: Request, session_id: Human):
    result = decide(service(request).runtime, session_id, approval_id, body, approve=False)
    return observe(request, result, "opsledger_human_rejected")


@router.post("/refund-executions", response_model=ExecutionResult)
def execute(body: ExecuteRefundInput, request: Request, session_id: Owner):
    executor = service(request)
    with executor.runtime.factory() as db:
        result = ToolRegistry(
            db,
            executor.runtime.kb,
            execution_service=executor,
            operator_session_id=session_id,
        ).execute("execute_refund", body.model_dump())
    request.app.state.telemetry.event(
        result.conversation_id,
        "opsledger_operation_outcome",
        operation_id=result.operation_id,
        status=result.status,
        lookup_attempts=result.lookup_attempts,
        payment_attempts=result.payment_attempts,
        artificial_backoff_ms=result.artificial_backoff_ms,
    )
    return result


@router.get("/operations/{operation_id}", response_model=OperationView)
def get_operation(operation_id: str, request: Request, session_id: Owner):
    runtime = service(request).runtime
    with runtime.factory() as db:
        operation, state, proposal = owned_operation(db, session_id, operation_id, runtime.now())
        idem = db.scalar(
            select(IdempotencyRecord).where(IdempotencyRecord.operation_id == operation_id)
        )
        outcome = (
            ExecutionResult.model_validate_json(json.dumps(idem.response_snapshot))
            if idem.response_snapshot
            else None
        )
        approval = approval_for(db, operation.id)
        return OperationView(
            operation_id=operation.id,
            conversation_id=operation.conversation_id,
            phase=state.phase,
            proposal_id=proposal.id,
            approval_status=approval.status,
            can_resume=(
                outcome is None
                and approval.status == "approved"
                and state.phase not in TERMINAL
                and (state.phase != "approved" or approval.expires_at > runtime.now())
                and (state.lease_until is None or state.lease_until <= runtime.now())
            ),
            outcome=outcome,
        )


@router.post("/operations/{operation_id}/resume", response_model=ExecutionResult)
def resume_operation(operation_id: str, body: ResumeInput, request: Request, session_id: Owner):
    executor = service(request)
    with executor.runtime.factory() as db:
        operation, state, proposal = owned_operation(
            db, session_id, operation_id, executor.runtime.now()
        )
        if proposal.id != body.proposal_id:
            raise ExecutionError("stale_proposal", "Check the current refund review.")
        _, idem = validate_binding(db, operation, state, proposal)
        arguments = ExecuteRefundInput(approved_operation_id=operation_id, idempotency_key=idem.key)
    return executor.execute(session_id, arguments)


@router.get("/operations/{operation_id}/trace", response_model=TraceView)
def trace(
    operation_id: str,
    request: Request,
    session_id: Owner,
    after_sequence: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=200)] = 100,
):
    runtime = service(request).runtime
    with runtime.factory() as db:
        operation, _, _ = owned_operation(db, session_id, operation_id, runtime.now())
        sequence = AuditEvent.details["sequence"].as_integer()
        rows = list(
            db.scalars(
                select(AuditEvent)
                .where(
                    AuditEvent.operation_id == operation_id,
                    sequence > after_sequence,
                )
                .order_by(sequence)
                .limit(limit + 1)
            )
        )
        return TraceView(
            operation_id=operation.id,
            conversation_id=operation.conversation_id,
            events=tuple(
                TraceEvent(
                    event_id=e.id,
                    operation_id=operation.id,
                    conversation_id=operation.conversation_id,
                    event_type=e.event_type,
                    created_at=e.created_at,
                    details=e.details,
                )
                for e in rows[:limit]
            ),
            next_sequence=rows[limit - 1].details["sequence"] if len(rows) > limit else None,
        )
