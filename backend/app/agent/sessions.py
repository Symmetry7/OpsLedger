"""SQL conversation ownership, bounded context, request replay and durable budgets."""

import hashlib
import json
from datetime import timedelta
from decimal import Decimal
from uuid import uuid4

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError

from app.agent.models import AgentQuota, AgentRun, AgentState
from app.agent.schemas import ChatResponse
from app.execution.models import ExecutionState, RefundProposal
from app.execution.proposals import approval_for
from app.execution.schemas import ExecutionError
from app.execution.sessions import require_session
from app.execution.state import lock_state, transition
from app.models import Conversation, Message, Order
from app.order_ids import parse_order_reference


def locked_state(db, conversation_id):
    db.execute(
        update(Conversation).where(Conversation.id == conversation_id).values(id=conversation_id)
    )
    row = db.get(AgentState, conversation_id, populate_existing=True)
    if row is None:
        row = AgentState(conversation_id=conversation_id, request={})
        db.add(row)
        db.flush()
    return row


def invalidate(db, state, now):
    if state.proposal_id:
        proposal = db.get(RefundProposal, state.proposal_id)
        execution = lock_state(db, proposal.operation_id)
        if execution.proposal_id != proposal.id:
            state.proposal_id = None
            return
        if execution.phase == "awaiting_approval":
            approval = approval_for(db, proposal.operation_id)
            approval.status = "expired"
            approval.decided_at = approval.decided_by = None
            from app.models import Operation

            transition(
                db,
                db.get(Operation, proposal.operation_id),
                execution,
                "stale",
                now,
                reason="conversation_request_changed",
            )
        elif execution.phase in {
            "approved",
            "validating",
            "validated",
            "cancelled",
            "payment_pending",
            "reconciling",
        }:
            raise ExecutionError(
                "operation_in_progress", "Resolve the current operation before changing request"
            )
    state.proposal_id = None


def change_request(db, state, request, now):
    conversation = db.get(Conversation, state.conversation_id)
    order = db.get(Order, request["order_id"])
    if order is None or order.account_id != conversation.account_id:
        raise ExecutionError("not_found", "Order not found in this conversation's account", 404)
    if state.request != request:
        invalidate(db, state, now)
        state.request = request
        conversation.order_id = order.id


def reserve(
    runtime,
    settings,
    session_id,
    conversation_id,
    body,
    message,
    *,
    bind_order=True,
    deterministic=False,
):
    now, token = runtime.now(), uuid4().hex
    digest = hashlib.sha256(
        json.dumps(body.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()
    reserve_tokens = (
        0
        if deterministic
        else settings.agent_max_llm_calls
        * (settings.agent_max_context_bytes + settings.agent_max_output_tokens + 2048)
    )
    with runtime.factory.begin() as db:
        owner = require_session(db, session_id, now)
        if owner.conversation_id != conversation_id:
            raise ExecutionError("not_found", "Conversation not found", 404)
        state = locked_state(db, conversation_id)
        previous = db.scalar(
            select(AgentRun).where(
                AgentRun.conversation_id == conversation_id, AgentRun.request_id == body.request_id
            )
        )
        if previous:
            if previous.request_digest != digest:
                raise ExecutionError(
                    "request_id_conflict", "Request ID belongs to a different chat input"
                )
            if previous.response:
                return ChatResponse.model_validate_json(json.dumps(previous.response))
            raise ExecutionError("chat_in_progress", "This chat request is already processing")
        if state.lease_until and state.lease_until > now:
            raise ExecutionError(
                "chat_in_progress", "Another turn is processing in this conversation"
            )
        prior = list(
            db.scalars(select(AgentRun).where(AgentRun.conversation_id == conversation_id))
        )
        if len(prior) >= settings.agent_max_ticket_requests:
            raise ExecutionError("ticket_request_limit", "Ticket request budget exhausted", 429)
        if (
            sum(run.charged_tokens for run in prior) + reserve_tokens
            > settings.agent_max_ticket_tokens
        ):
            raise ExecutionError(
                "ticket_token_limit", "Ticket token budget cannot reserve another run", 429
            )
        if (
            sum(run.created_at > now - timedelta(minutes=1) for run in prior)
            >= settings.agent_requests_per_minute
        ):
            raise ExecutionError("request_rate_limit", "Conversation request rate exceeded", 429)
        bucket = "global:" + now.date().isoformat()
        if db.get(AgentQuota, bucket) is None:
            try:
                with db.begin_nested():
                    db.add(AgentQuota(bucket=bucket, requests=0))
                    db.flush()
            except IntegrityError:
                pass
        changed = db.execute(
            update(AgentQuota)
            .where(
                AgentQuota.bucket == bucket,
                AgentQuota.requests < settings.agent_global_requests_per_day,
            )
            .values(requests=AgentQuota.requests + 1)
        )
        if changed.rowcount != 1:
            raise ExecutionError(
                "global_request_limit", "Public-demo daily request budget exhausted", 429
            )
        if state.proposal_id and not body.resume_approved:
            proposal = db.get(RefundProposal, state.proposal_id)
            execution = db.get(ExecutionState, proposal.operation_id)
            if (
                approval_for(db, proposal.operation_id).status == "approved"
                and execution.proposal_id == proposal.id
                and execution.phase
                not in {
                    "succeeded",
                    "recovered",
                    "compensated",
                    "failed",
                    "escalated",
                    "expired",
                    "stale",
                }
            ):
                # Keep the approved operation available to the existing execution
                # and reconciliation endpoints if a response was lost.
                raise ExecutionError(
                    "approved_refund_unresolved",
                    "Check the approved refund’s status before continuing this conversation.",
                    409,
                )
        reference = parse_order_reference(message)
        supplied = {reference.order_id} if reference.order_id else set()
        if reference.error == "ambiguous_order" and bind_order:
            raise ExecutionError("ambiguous_order", "Specify one active order per request", 422)
        if body.request_update:
            change_request(db, state, body.request_update.model_dump(mode="json"), now)
        elif (
            bind_order
            and supplied
            and next(iter(supplied)) != db.get(Conversation, conversation_id).order_id
        ):
            change_request(
                db,
                state,
                {
                    "order_id": next(iter(supplied)),
                    "reason": "return",
                    "merchandise_condition": "unknown",
                },
                now,
            )
        state.lease_token, state.lease_until = (
            token,
            now + timedelta(seconds=settings.agent_request_timeout_seconds + 5),
        )
        run = AgentRun(
            id=f"AR-{uuid4().hex}",
            conversation_id=conversation_id,
            request_id=body.request_id,
            request_digest=digest,
            status="running",
            reserved_tokens=reserve_tokens,
            charged_tokens=reserve_tokens,
            events=[],
            created_at=now,
        )
        db.add(run)
        sequence = (
            db.scalar(
                select(func.coalesce(func.max(Message.sequence), 0)).where(
                    Message.conversation_id == conversation_id
                )
            )
            + 1
        )
        db.add(
            Message(
                id=f"MSG-{uuid4().hex}",
                conversation_id=conversation_id,
                sequence=sequence,
                role="user",
                content=message,
                created_at=now,
            )
        )
        db.flush()
        return run.id, token


def fenced(db, conversation_id, token, now):
    state = locked_state(db, conversation_id)
    if state.lease_token != token or not state.lease_until or state.lease_until <= now:
        raise ExecutionError("chat_lease_lost", "Chat processing claim expired")
    return state


def append_event(runtime, run_id, kind, details):
    # Callers supply explicit sanitized metadata; never arbitrary raw user/model/tool text.
    with runtime.factory.begin() as db:
        run = db.get(AgentRun, run_id)
        locked_state(db, run.conversation_id)
        if len(run.events) < 80:
            run.events = [
                *run.events,
                {
                    "sequence": len(run.events) + 1,
                    "type": kind,
                    "created_at": runtime.now().isoformat(),
                    **details,
                },
            ]


def finish(runtime, conversation_id, token, response, calls):
    with runtime.factory.begin() as db:
        state = fenced(db, conversation_id, token, runtime.now())
        run = db.get(AgentRun, response.run_id)
        run.status, run.finished_at = response.status, runtime.now()
        # Unknown/failed-call usage keeps the conservative reservation, not a fabricated zero.
        if calls == 0:
            run.charged_tokens = 0
        elif len(response.model_usage) == calls and all(
            m.total_tokens is not None for m in response.model_usage
        ):
            run.charged_tokens = sum(m.total_tokens for m in response.model_usage)
        sequence = (
            db.scalar(
                select(func.max(Message.sequence)).where(Message.conversation_id == conversation_id)
            )
            + 1
        )
        db.add(
            Message(
                id=f"MSG-{uuid4().hex}",
                conversation_id=conversation_id,
                sequence=sequence,
                role="assistant",
                content=response.assistant_response,
                created_at=runtime.now(),
            )
        )
        rows = list(db.scalars(select(AgentRun).where(AgentRun.conversation_id == conversation_id)))
        usages = [u for r in rows if r.response for u in r.response.get("model_usage", [])]
        usages += [u.model_dump(mode="json") for u in response.model_usage]
        model_calls = sum(e["type"] == "model.started" for r in rows for e in r.events)

        def known_sum(field, monetary=False):
            if len(usages) != model_calls or any(u.get(field) is None for u in usages):
                return None
            total = sum(Decimal(u[field]) if monetary else u[field] for u in usages)
            return str(total) if monetary else total

        actual_cost = known_sum("provider_reported_cost_usd", True)
        estimate = known_sum("estimated_cost_usd", True)
        response = response.model_copy(
            update={
                "message_sequence": sequence,
                "ticket_usage": {
                    "requests": len(rows),
                    "charged_token_budget": sum(r.charged_tokens for r in rows),
                    "budget_basis": "provider usage when complete; reservation otherwise",
                    "llm_calls": model_calls,
                    "input_tokens": known_sum("input_tokens"),
                    "output_tokens": known_sum("output_tokens"),
                    "total_tokens": known_sum("total_tokens"),
                    "provider_reported_cost_usd": actual_cost,
                    "estimated_cost_usd": estimate,
                    "cost_per_resolved_ticket_usd": actual_cost
                    if response.status == "resolved"
                    else None,
                    "estimated_cost_per_resolved_ticket_usd": estimate
                    if response.status == "resolved"
                    else None,
                },
            }
        )
        run.response = response.model_dump(mode="json")
        state.lease_token = state.lease_until = None
        db.get(Conversation, conversation_id).status = (
            "resolved"
            if response.status == "resolved"
            else "escalated"
            if response.status in {"abstained", "escalated"}
            else "open"
        )
        return response
