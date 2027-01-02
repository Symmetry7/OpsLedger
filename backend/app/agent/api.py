import json
from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from sqlalchemy import select

from app.agent.models import AgentRun, AgentState
from app.agent.schemas import (
    AgentTrace,
    ChatInput,
    ChatResponse,
    ConversationView,
    HistoryMessage,
    ScopedOrderRow,
    SupportOrder,
)
from app.agent.sessions import change_request, locked_state
from app.execution.api import Owner
from app.execution.models import ExecutionState, RefundProposal
from app.execution.proposals import proposal_view, quote_refund, reserve_proposal
from app.execution.schemas import (
    ExecutionError,
    ProposalInput,
    ProposalView,
    Receipt,
    RefundReview,
    ReviewInput,
)
from app.execution.sessions import SUPPORT_ACCOUNT, require_session
from app.guards.injection import inspect_text
from app.models import Conversation, Message, Operation, Order, Refund, Shipment
from app.tools.order_lookup import facts_from_order, load_order

router = APIRouter(prefix="/api", tags=["agent"])


@router.get("/conversations/{conversation_id}", response_model=ConversationView)
def conversation(
    conversation_id: str,
    request: Request,
    session_id: Owner,
    after_sequence: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
):
    """Reload persisted history and current proposal without inference or state changes."""
    runtime = request.app.state.execution_service.runtime
    with runtime.factory() as db:
        owner = require_session(db, session_id, runtime.now())
        if owner.conversation_id != conversation_id:
            raise ExecutionError("not_found", "Conversation not found", 404)
        row = db.get(Conversation, conversation_id)
        messages = list(
            db.scalars(
                select(Message)
                .where(
                    Message.conversation_id == conversation_id, Message.sequence > after_sequence
                )
                .order_by(Message.sequence)
                .limit(limit + 1)
            )
        )
        state = db.get(AgentState, conversation_id)
        proposal = (
            db.get(RefundProposal, state.proposal_id) if state and state.proposal_id else None
        )
        checkpoint = db.get(ExecutionState, proposal.operation_id) if proposal else None
        if proposal and (
            proposal.session_id != session_id
            or not checkpoint
            or checkpoint.proposal_id != proposal.id
        ):
            proposal = None
        latest = db.scalar(
            select(AgentRun)
            .where(AgentRun.conversation_id == conversation_id, AgentRun.finished_at.is_not(None))
            .order_by(
                # The persisted ticket ordinal also orders turns under an injected
                # fixed clock; random run IDs are not a chronological sequence.
                AgentRun.response["ticket_usage"]["requests"].as_integer().desc(),
                AgentRun.created_at.desc(),
                AgentRun.id.desc(),
            )
            .limit(1)
        )
        active = (
            db.scalar(
                select(AgentRun)
                .where(AgentRun.conversation_id == conversation_id, AgentRun.finished_at.is_(None))
                .order_by(AgentRun.created_at.desc())
                .limit(1)
            )
            if state and state.lease_until and state.lease_until > runtime.now()
            else None
        )
        order = load_order(db, row.order_id) if row.order_id else None
        facts = facts_from_order(order) if order and order.account_id == row.account_id else None
        source_rows = db.scalars(
            select(AgentRun).where(
                AgentRun.conversation_id == conversation_id,
                AgentRun.response["message_sequence"]
                .as_integer()
                .in_([m.sequence for m in messages]),
            )
        )
        sources = {
            r.response["message_sequence"]: ChatResponse.model_validate_json(
                json.dumps(r.response)
            ).citations
            for r in source_rows
        }
        refunds = db.scalars(
            select(Refund)
            .join(Operation, Operation.id == Refund.operation_id)
            .join(Order, Order.id == Refund.order_id)
            .where(Operation.conversation_id == conversation_id, Order.account_id == row.account_id)
            .order_by(Refund.created_at.desc(), Refund.id)
            .limit(20)
        )
        return ConversationView(
            conversation_id=row.id,
            active_order_id=facts.order_id if facts else None,
            account_id=row.account_id if row.account_id != SUPPORT_ACCOUNT else None,
            active_order=SupportOrder(
                id=order.id,
                product_name=order.product_name,
                quantity=order.quantity,
                sku=order.sku,
                account_tier=order.account.tier,
                purchased_at=order.purchased_at,
                total_minor=order.total_minor,
                currency=order.currency,
                verified_defective=order.is_defective,
                flagged_note=order.customer_notes[:500]
                if inspect_text(order.customer_notes)
                else None,
                status=order.status,
                shipments=facts.shipments,
                refunds=facts.refunds,
            )
            if facts
            else None,
            status=row.status,
            messages=tuple(
                HistoryMessage(
                    message_id=m.id,
                    sequence=m.sequence,
                    role=m.role,
                    content=m.content,
                    created_at=m.created_at,
                    citations=sources.get(m.sequence, ()),
                )
                for m in messages[:limit]
            ),
            next_sequence=messages[limit - 1].sequence if len(messages) > limit else None,
            receipts=tuple(
                Receipt(
                    refund_id=r.id,
                    order_id=r.order_id,
                    amount_minor=r.amount_minor,
                    currency=r.currency,
                    provider_reference=r.provider_reference,
                    created_at=r.created_at,
                )
                for r in refunds
            ),
            current_proposal=proposal_view(
                db,
                db.get(Operation, proposal.operation_id),
                checkpoint,
                proposal,
            )
            if proposal
            else None,
            latest_response=ChatResponse.model_validate_json(json.dumps(latest.response))
            if latest
            else None,
            active_run=AgentTrace(
                run_id=active.id,
                conversation_id=conversation_id,
                status=active.status,
                events=tuple(active.events),
            )
            if active
            else None,
        )


def conversation_owner(db, runtime, session_id, conversation_id):
    owner = require_session(db, session_id, runtime.now())
    if owner.conversation_id != conversation_id:
        raise ExecutionError("not_found", "Conversation not found", 404)
    return owner


@router.get("/conversations/{conversation_id}/orders", response_model=list[ScopedOrderRow])
def scoped_orders(
    conversation_id: str,
    request: Request,
    session_id: Owner,
    limit: Annotated[int, Query(ge=1, le=50)] = 25,
    offset: Annotated[int, Query(ge=0, le=100000)] = 0,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    region: Annotated[str | None, Query(max_length=10)] = None,
):
    runtime = request.app.state.execution_service.runtime
    with runtime.factory() as db:
        conversation_owner(db, runtime, session_id, conversation_id)
        account_id = db.get(Conversation, conversation_id).account_id
        if account_id == SUPPORT_ACCOUNT:
            return []
        shipment = (
            select(Shipment.status)
            .where(Shipment.order_id == Order.id)
            .order_by(Shipment.id)
            .limit(1)
            .scalar_subquery()
        )
        query = (
            select(Order, shipment, Refund.amount_minor)
            .outerjoin(Refund, Refund.order_id == Order.id)
            .where(Order.account_id == account_id)
            .order_by(Order.id)
        )
        if q:
            query = query.where(
                Order.id.icontains(q, autoescape=True)
                | Order.product_name.icontains(q, autoescape=True)
            )
        if status:
            query = query.where(Order.status == status)
        if region:
            query = query.where(Order.region == region)
        return [
            ScopedOrderRow(
                id=order.id,
                product_name=order.product_name,
                sku=order.sku,
                account_id=order.account_id,
                region=order.region,
                status=order.status,
                shipment_status=shipment_status,
                total_minor=order.total_minor,
                currency=order.currency,
                refund_amount_minor=amount,
            )
            for order, shipment_status, amount in db.execute(query.limit(limit).offset(offset))
        ]


@router.get("/conversations/{conversation_id}/refund-review", response_model=RefundReview | None)
def current_refund_review(conversation_id: str, request: Request, session_id: Owner):
    runtime = request.app.state.execution_service.runtime
    with runtime.factory() as db:
        owner = conversation_owner(db, runtime, session_id, conversation_id)
        order_id = db.get(Conversation, conversation_id).order_id
        state = db.get(AgentState, conversation_id)
        if not order_id or not state:
            return None
        saved = state.request if state.request.get("order_id") == order_id else {}
        pending = state.pending or {}
        condition = pending.get("condition") if pending.get("order_id") == order_id else None
        arguments = ProposalInput(
            order_id=order_id,
            reason=saved.get("reason", "return"),
            merchandise_condition=condition or saved.get("merchandise_condition", "unknown"),
        )
        return quote_refund(runtime, db, owner, arguments)


@router.post("/conversations/{conversation_id}/refund-quote", response_model=RefundReview)
def selected_refund_review(
    conversation_id: str, body: ProposalInput, request: Request, session_id: Owner
):
    runtime = request.app.state.execution_service.runtime
    with runtime.factory() as db:
        owner = conversation_owner(db, runtime, session_id, conversation_id)
        return quote_refund(runtime, db, owner, body)


@router.post("/conversations/{conversation_id}/refund-review", response_model=ProposalView)
def review_refund(conversation_id: str, body: ReviewInput, request: Request, session_id: Owner):
    runtime = request.app.state.execution_service.runtime
    with runtime.factory.begin() as db:
        owner = conversation_owner(db, runtime, session_id, conversation_id)
        state = locked_state(db, conversation_id)
        now = runtime.now()
        if state.lease_until and state.lease_until > now:
            raise ExecutionError("chat_in_progress", "Wait for the current reply before reviewing.")
        change_request(db, state, body.request.model_dump(mode="json"), now)
        proposal = reserve_proposal(
            runtime, db, owner, body.request, expected_quote=body.quote_reference
        )
        state.proposal_id = proposal.proposal_id
        return proposal


@router.post("/conversations/{conversation_id}/chat", response_model=ChatResponse)
async def chat(
    conversation_id: str, body: ChatInput, request: Request, response: Response, session_id: Owner
):
    result = await request.app.state.agent_service.chat(session_id, conversation_id, body)
    if result.status == "provider_unavailable":
        response.status_code = 429 if result.error_code == "provider_quota_exceeded" else 503
    elif result.status == "limit_exceeded":
        response.status_code = 429
    return result


@router.get("/agent-runs/{run_id}", response_model=AgentTrace)
def trace(run_id: str, request: Request, session_id: Owner):
    runtime = request.app.state.execution_service.runtime
    with runtime.factory() as db:
        owner = require_session(db, session_id, runtime.now())
        run = db.get(AgentRun, run_id)
        if run is None or run.conversation_id != owner.conversation_id:
            raise ExecutionError("not_found", "Agent run not found", 404)
        return AgentTrace(
            run_id=run.id,
            conversation_id=run.conversation_id,
            status=run.status,
            events=tuple(run.events),
        )
