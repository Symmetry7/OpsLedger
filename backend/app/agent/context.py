"""Only the bounded SQL history projection and verified request state reach ADK."""

import json

from sqlalchemy import select

from app.agent.models import AgentState
from app.execution.models import RefundProposal
from app.execution.proposals import approval_for
from app.models import Conversation, Message


def prepare_context(runtime, settings, conversation_id):
    with runtime.factory() as db:
        conversation = db.get(Conversation, conversation_id)
        state = db.get(AgentState, conversation_id)
        recent = list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.sequence.desc())
                .limit(settings.agent_history_messages + 1)
            )
        )
        # Exclude this turn's already-stored user message. History is data, not instructions.
        history = [{"role": m.role, "text": m.content[:800]} for m in reversed(recent[1:])]
        proposal = db.get(RefundProposal, state.proposal_id) if state.proposal_id else None
        return {
            "active_order_id": conversation.order_id,
            "last_intent": state.last_intent,
            "request": state.request,
            "approval_status": approval_for(db, proposal.operation_id).status if proposal else None,
            "fresh_lookup_required_before_eligibility": True,
            "history_untrusted": history,
        }


def bounded_message(context, message):
    return json.dumps(
        {"server_context": context, "user_message_untrusted": message}, separators=(",", ":")
    )
