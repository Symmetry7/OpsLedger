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
    SupportOrder,
)
from app.execution.api import Owner
from app.execution.models import ExecutionState, RefundProposal
from app.execution.proposals import proposal_view
from app.execution.schemas import ExecutionError
from app.execution.sessions import SUPPORT_ACCOUNT, require_session
from app.models import Conversation, Message, Operation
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
        return ConversationView(
            conversation_id=row.id,
            active_order_id=facts.order_id if facts else None,
            account_id=row.account_id if row.account_id != SUPPORT_ACCOUNT else None,
            active_order=SupportOrder(
                id=order.id,
                product_name=order.product_name,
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
            current_proposal=proposal_view(
                db,
                db.get(Operation, proposal.operation_id),
                db.get(ExecutionState, proposal.operation_id),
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
