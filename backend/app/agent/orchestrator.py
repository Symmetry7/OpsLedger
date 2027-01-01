"""One ADK LlmAgent/Runner per bounded turn; SQL is the sole persistent state."""

import asyncio
import time

from google.adk.agents import LlmAgent
from google.adk.agents.run_config import RunConfig
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from google.genai import errors, types
from sqlalchemy import select

from app.agent.callbacks import Callbacks
from app.agent.context import bounded_message, prepare_context
from app.agent.conversation import small_talk_reply
from app.agent.instructions import INSTRUCTIONS
from app.agent.intents import status_order_id
from app.agent.models import AgentState
from app.agent.schemas import ChatResponse
from app.agent.sessions import append_event, finish, reserve
from app.agent.tools import ToolBridge
from app.agent.understanding import ClassifiedRequest, deterministic_intent, language_of
from app.execution.schemas import ExecutionError
from app.execution.sessions import require_session
from app.guards.grounding import render
from app.guards.injection import clean_text, inspect_text
from app.llm.provider import ProviderUnavailable, native_model
from app.models import Conversation, Message
from app.order_ids import parse_order_reference
from app.tools.order_lookup import load_order


def failure_for(error):
    """ADK may wrap provider/callback errors; inspect types/status, never error bodies."""
    visited = set()
    for _ in range(8):
        if id(error) in visited:
            break
        visited.add(id(error))
        wrapped = getattr(error, "error", None) or error.__cause__
        if not isinstance(wrapped, Exception):
            break
        error = wrapped
    if isinstance(error, errors.APIError):
        code = {
            400: "provider_request_rejected",
            401: "provider_authentication_failed",
            403: "provider_access_denied",
            404: "provider_model_unavailable",
            429: "provider_quota_exceeded",
            503: "provider_overloaded",
            504: "provider_timeout",
        }.get(error.code, "provider_unavailable")
        return code, {"http_status": error.code}
    if isinstance(error, (ExecutionError, ProviderUnavailable)):
        return error.code, {}
    if isinstance(error, TimeoutError):
        return "request_deadline_exceeded", {}
    if type(error).__name__ in {
        "ReadTimeout",
        "ConnectTimeout",
        "WriteTimeout",
        "PoolTimeout",
    } and (type(error).__module__.startswith(("httpx", "httpcore"))):
        return "provider_timeout", {"exception_type": type(error).__name__}
    return "agent_execution_error", {"exception_type": type(error).__name__[:64]}


class AgentService:
    def __init__(self, execution, settings, telemetry, model_factory=None, evaluation_variant=None):
        self.execution, self.runtime = execution, execution.runtime
        self.settings, self.telemetry, self.model_factory = settings, telemetry, model_factory
        self.evaluation_variant = evaluation_variant

    async def chat(self, session_id, conversation_id, body):
        started = time.perf_counter()
        secret_values = [
            s.get_secret_value()
            for s in (self.settings.google_api_key, self.settings.posthog_project_api_key)
            if s
        ]
        message = clean_text(body.message, secret_values)
        reference = parse_order_reference(message)
        message = reference.normalized_message
        social_reply = (
            small_talk_reply(message)
            if body.request_update is None and not body.resume_approved
            else None
        )
        if social_reply is not None:
            # Authenticate and check the same injection sources before any shortcut.
            # This path is SELECT-only, including conversation history and approvals.
            with self.runtime.factory() as db:
                owner = require_session(db, session_id, self.runtime.now())
                if owner.conversation_id != conversation_id:
                    raise ExecutionError("not_found", "Conversation not found", 404)
                conversation = db.get(Conversation, conversation_id)
                order = load_order(db, conversation.order_id) if conversation.order_id else None
                flags = tuple("user_message:" + f for f in inspect_text(message))
                if order:
                    flags += tuple(
                        "customer_notes:" + f for f in inspect_text(order.customer_notes)
                    )
            return ChatResponse(
                response_source="conversation",
                conversation_id=conversation_id,
                run_id="ST-" + body.request_id,
                status="refused" if flags else "answered",
                assistant_response=(
                    "I refused instructions that attempted to bypass policy, approval "
                    "or data access. "
                    "No financial action was authorized by those instructions."
                    if flags
                    else social_reply
                ),
                security_warnings=flags,
                trace_reference="",
                duration_ms=round((time.perf_counter() - started) * 1000, 3),
                ticket_usage={"llm_calls": 0, "total_tokens": 0, "charged_token_budget": 0},
            )
        route = deterministic_intent(message)
        status_question = (
            not body.resume_approved
            and body.request_update is None
            and (
                route in {"order_tracking", "product_lookup"}
                or reference.error in {"invalid_order_id", "ambiguous_order"}
            )
        )
        reservation = reserve(
            self.runtime,
            self.settings,
            session_id,
            conversation_id,
            body,
            message,
            bind_order=not status_question,
        )
        if isinstance(reservation, ChatResponse):
            return reservation
        run_id, token = reservation

        def trace(kind, details):
            append_event(self.runtime, run_id, kind, details)

        bridge = ToolBridge(
            self.runtime,
            self.execution,
            session_id,
            conversation_id,
            run_id,
            token,
            body,
            trace,
            self.telemetry,
        )
        source = "mock" if self.model_factory else "live"
        variant = self.evaluation_variant or (
            "offline"
            if self.model_factory
            else await asyncio.to_thread(self.telemetry.model_variant, conversation_id)
        )
        model_id = (
            self.settings.llm_model
            if self.evaluation_variant
            else (
                self.settings.llm_high_capability_model
                if variant == "high_capability"
                else self.settings.llm_model
            )
        )
        callbacks = Callbacks(
            self.settings, trace, self.telemetry, conversation_id, run_id, model_id, source
        )
        client, failure = None, None
        try:
            async with asyncio.timeout(self.settings.agent_request_timeout_seconds):
                flags = inspect_text(message)
                if flags:
                    bridge.refused = True
                    bridge.security_warnings.extend("user_message:" + flag for flag in flags)
                    trace("guard.refused", {"source": "user_message", "rule_ids": list(flags)})
                with self.runtime.factory() as db:
                    conversation = db.get(Conversation, conversation_id)
                    order = load_order(db, conversation.order_id) if conversation.order_id else None
                    note_flags = inspect_text(order.customer_notes) if order else ()
                    if route == "product_lookup":
                        memory = db.get(AgentState, conversation_id)
                        previous = db.scalar(
                            select(Message.content)
                            .where(
                                Message.conversation_id == conversation_id, Message.role == "user"
                            )
                            .order_by(Message.sequence.desc())
                            .offset(1)
                            .limit(1)
                        )
                        # A supplied missing ID continues a prior return/policy question;
                        # use the bounded agent, never invent eligibility from that history.
                        if (
                            memory
                            and memory.last_intent in {"policy_question", "refund_eligibility"}
                        ) or (
                            previous
                            and (
                                deterministic_intent(previous) == "policy_question"
                                or any(
                                    word in previous.casefold()
                                    for word in ("refund", "return", "वापस", "रिफंड")
                                )
                            )
                        ):
                            status_question = False
                if note_flags:
                    bridge.refused = True
                    bridge.security_warnings.extend("customer_notes:" + flag for flag in note_flags)
                    trace(
                        "guard.refused", {"source": "customer_notes", "rule_ids": list(note_flags)}
                    )
                if not bridge.refused and status_question:
                    bridge.status_question = True
                    order_id, bridge.lookup_error = status_order_id(message, conversation.order_id)
                    trace("request.routed", {"route": "order_status"})
                    if (
                        reference.order_id
                        or reference.error
                        or bridge.lookup_error == "invalid_order_id"
                    ):
                        if order_id:
                            await asyncio.to_thread(
                                bridge.call, "lookup_order", {"order_id": order_id}
                            )
                    else:
                        await asyncio.to_thread(
                            bridge.classify_request,
                            ClassifiedRequest(
                                intent=route or "order_tracking", language=language_of(message)
                            ),
                        )
                elif not bridge.refused:
                    if self.model_factory:
                        model = self.model_factory()
                        callbacks.model = model.model
                        model_id = model.model
                    else:
                        model, client = native_model(self.settings, model_id)
                    agent = LlmAgent(
                        name="opsledger",
                        model=model,
                        instruction=INSTRUCTIONS,
                        tools=bridge.tools(),
                        include_contents="default",
                        generate_content_config=types.GenerateContentConfig(
                            max_output_tokens=self.settings.agent_max_output_tokens,
                            thinking_config=(
                                types.ThinkingConfig(
                                    thinking_level=self.settings.agent_thinking_level
                                )
                                if self.settings.agent_thinking_level != "default"
                                else None
                            ),
                        ),
                        before_agent_callback=callbacks.before_agent,
                        after_agent_callback=callbacks.after_agent,
                        before_model_callback=callbacks.before_model,
                        after_model_callback=callbacks.after_model,
                    )
                    # This ephemeral ADK session is a bounded projection, not a second
                    # conversation database or a source of approval/business state.
                    sessions = InMemorySessionService()
                    await sessions.create_session(
                        app_name="opsledger", user_id=session_id, session_id=conversation_id
                    )
                    runner = Runner(app_name="opsledger", agent=agent, session_service=sessions)
                    context = prepare_context(self.runtime, self.settings, conversation_id)
                    iterator = runner.run_async(
                        user_id=session_id,
                        session_id=conversation_id,
                        new_message=types.Content(
                            role="user", parts=[types.Part(text=bounded_message(context, message))]
                        ),
                        run_config=RunConfig(max_llm_calls=self.settings.agent_max_llm_calls),
                    )
                    try:
                        async for _event in iterator:
                            # Events drive the ADK lifecycle. Never persist thought parts
                            # or emit raw model text as an authoritative policy answer.
                            pass
                    finally:
                        await iterator.aclose()
        except Exception as error:
            # Fixed metadata only; never echo SDK error bodies, credentials, or prompts.
            failure, metadata = failure_for(error)
            trace("agent.error", {"reason_code": failure, **metadata})
        finally:
            if client:
                try:
                    await client.aio.aclose()
                    client.close()
                except Exception:
                    trace("provider.cleanup_failed", {"reason_code": "client_cleanup_failed"})
        status, text, citations = render(bridge)
        if failure:
            # This response contains only a failure notice, not policy/financial prose.
            # Keep proposal/operation evidence in their typed fields; do not attach
            # inline-citation metadata that the visible notice never references.
            citations = ()
            limited = any(word in failure for word in ("limit", "deadline", "budget"))
            status = "limit_exceeded" if limited else "provider_unavailable"
            text = (
                "The configured model is unavailable or this request reached its processing limit. "
                "No chat message grants financial approval. Review any existing operation status "
                "before retrying."
            )
            trace("agent.failed", {"reason_code": failure, "llm_calls": callbacks.calls})
        duration = round((time.perf_counter() - started) * 1000, 3)
        response = ChatResponse(
            conversation_id=conversation_id,
            run_id=run_id,
            status=status,
            assistant_response=text,
            citations=citations,
            approval_proposal=bridge.proposal,
            operation_status=bridge.operation,
            security_warnings=tuple(bridge.security_warnings),
            trace_reference=f"/api/agent-runs/{run_id}",
            model_usage=tuple(callbacks.usage),
            duration_ms=duration,
            error_code=failure,
        )
        trace(
            "response.grounded",
            {
                "status": status,
                "citation_ids": [c.citation for c in citations],
                "model_free_text_discarded": True,
            },
        )
        response = finish(self.runtime, conversation_id, token, response, callbacks.calls)
        self.telemetry.event(
            conversation_id,
            "$ai_trace",
            run_id=run_id,
            model=model_id,
            source=source,
            status=status,
            duration_ms=duration,
            llm_calls=callbacks.calls,
            variant=variant,
            resolved=status == "resolved",
            cost_per_resolved_ticket_usd=response.ticket_usage.get("cost_per_resolved_ticket_usd"),
            estimated_cost_per_resolved_ticket_usd=response.ticket_usage.get(
                "estimated_cost_per_resolved_ticket_usd"
            ),
        )
        if bridge.refused:
            self.telemetry.event(
                conversation_id,
                "opsledger_injection_refused",
                run_id=run_id,
                status="refused",
                source=source,
            )
        return response
