"""ADK callbacks enforce call/context bounds and record observable metadata only."""

import json
import time

from app.agent.schemas import ModelUsage
from app.execution.schemas import ExecutionError
from app.llm.usage import estimated_cost


class Callbacks:
    def __init__(self, settings, trace, telemetry, conversation_id, run_id, model, source):
        self.settings, self.trace, self.telemetry = settings, trace, telemetry
        self.conversation_id, self.run_id, self.model, self.source = (
            conversation_id,
            run_id,
            model,
            source,
        )
        self.calls, self.usage, self.started = 0, [], None

    def before_model(self, callback_context, llm_request):
        if self.calls >= self.settings.agent_max_llm_calls:
            raise ExecutionError("llm_call_limit", "Maximum LLM calls reached", 429)
        projection = {
            "contents": [
                c.model_dump(mode="json", exclude_none=True) for c in llm_request.contents
            ],
            "config": llm_request.config.model_dump(mode="json", exclude_none=True),
        }
        context_bytes = len(json.dumps(projection, ensure_ascii=False).encode())
        if context_bytes > self.settings.agent_max_context_bytes:
            raise ExecutionError("context_limit", "Maximum model context size reached", 429)
        self.calls += 1
        self.started = time.perf_counter()
        self.trace(
            "model.started",
            {"model": self.model, "call": self.calls, "context_bytes": context_bytes},
        )

    def after_model(self, callback_context, llm_response):
        duration = (time.perf_counter() - self.started) * 1000
        usage = llm_response.usage_metadata
        inputs = usage.prompt_token_count if usage else None
        outputs = usage.candidates_token_count if usage else None
        thinking = usage.thoughts_token_count if usage else None
        total = usage.total_token_count if usage else None
        cost_outputs = (
            total - inputs
            if total is not None and inputs is not None and total >= inputs
            else outputs
        )
        observation = ModelUsage(
            provider="Google Gemini" if self.source == "live" else "offline_test_provider",
            model=self.model,
            source=self.source,
            input_tokens=inputs,
            output_tokens=outputs,
            total_tokens=total,
            thinking_tokens=thinking,
            cached_input_tokens=usage.cached_content_token_count if usage else None,
            provider_reported_cost_usd=None,
            estimated_cost_usd=estimated_cost(
                self.settings.llm_token_prices.get(self.model), inputs, cost_outputs
            )
            if self.source == "live"
            else None,
            duration_ms=round(duration, 3),
        )
        self.usage.append(observation)
        self.trace("model.completed", observation.model_dump(mode="json"))
        self.telemetry.event(
            self.conversation_id,
            "$ai_generation",
            run_id=self.run_id,
            **observation.model_dump(mode="json"),
        )

    def before_agent(self, callback_context):
        self.trace("agent.started", {"framework": "google-adk", "source": self.source})

    def after_agent(self, callback_context):
        self.trace("agent.completed", {"llm_calls": self.calls})
