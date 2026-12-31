"""Offline boundary checks; none of these assertions establish live model quality."""

import importlib.util
import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest
from google.adk.models.llm_response import LlmResponse
from google.genai import types

from app.agent.callbacks import Callbacks
from app.agent.orchestrator import failure_for
from app.config import Settings
from app.execution.schemas import ExecutionError
from app.llm.provider import ProviderUnavailable, native_model
from app.observability.posthog import Telemetry


def callbacks(**kwargs):
    settings = Settings(_env_file=None, **kwargs)
    events = []
    callback = Callbacks(
        settings,
        lambda kind, data: events.append((kind, data)),
        Telemetry(settings),
        "conversation",
        "run",
        "gemini-test",
        "live",
    )
    return callback, events


def request(text):
    return SimpleNamespace(
        contents=[types.Content(role="user", parts=[types.Part(text=text)])],
        config=types.GenerateContentConfig(),
    )


def test_serialized_context_limit_prevents_a_provider_call():
    callback, events = callbacks(agent_max_context_bytes=4000)
    with pytest.raises(ExecutionError, match="context"):
        callback.before_model(None, request("x" * 5000))
    assert callback.calls == 0
    assert events == []


def test_usage_comes_from_sdk_and_thinking_is_included_in_cost_estimate():
    callback, events = callbacks(llm_token_prices={"gemini-test": (Decimal("1"), Decimal("5"))})
    callback.before_model(None, request("hello"))
    callback.after_model(
        None,
        LlmResponse(
            usage_metadata=types.GenerateContentResponseUsageMetadata(
                prompt_token_count=100,
                candidates_token_count=20,
                thoughts_token_count=30,
                total_token_count=150,
            )
        ),
    )
    usage = callback.usage[0]
    assert usage.total_tokens == 150
    assert usage.thinking_tokens == 30
    assert Decimal(usage.estimated_cost_usd) == Decimal("0.000350")
    assert usage.provider_reported_cost_usd is None
    assert [kind for kind, _ in events] == ["model.started", "model.completed"]


def test_missing_provider_usage_is_not_fabricated():
    callback, _ = callbacks()
    callback.before_model(None, request("hello"))
    callback.after_model(None, LlmResponse())
    assert callback.usage[0].total_tokens is None
    assert callback.usage[0].estimated_cost_usd is None


@pytest.mark.parametrize(
    "key,model,code",
    [
        (None, "gemini-test", "google_api_key_missing"),
        ("synthetic-key", "", "verified_model_not_configured"),
    ],
)
def test_native_provider_fails_closed_before_network(key, model, code):
    with pytest.raises(ProviderUnavailable) as result:
        native_model(Settings(_env_file=None, google_api_key=key), model)
    assert result.value.code == code


def test_gemini_gate_redacts_sdk_error_payload():
    script = Path(__file__).resolve().parents[1] / "scripts/check_gemini.py"
    spec = importlib.util.spec_from_file_location("check_gemini", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    error = SimpleNamespace(
        code=400,
        details={
            "error": {
                "status": "INVALID_ARGUMENT",
                "message": "never-emit-this-secret",
                "details": [{"reason": "API_KEY_INVALID", "metadata": {"key": "private-key"}}],
            }
        },
    )
    observation = module.safe_error(error)
    assert observation == {
        "http_status": 400,
        "provider_error_codes": ["API_KEY_INVALID", "INVALID_ARGUMENT"],
    }
    assert "secret" not in json.dumps(observation)
    assert "private-key" not in json.dumps(observation)


@pytest.mark.parametrize(
    "code,expected",
    [(429, "provider_quota_exceeded"), (504, "provider_timeout"), (503, "provider_overloaded")],
)
def test_wrapped_adk_provider_errors_retain_sanitized_category(code, expected):
    from google.genai.errors import APIError

    original = APIError(code, {"error": {"message": "secret-not-for-logs"}})
    wrapped = RuntimeError("private-wrapper-message")
    wrapped.error = original
    reason, metadata = failure_for(wrapped)
    assert reason == expected
    assert metadata == {"http_status": code}
    assert "secret" not in json.dumps((reason, metadata))


def test_wrapped_callback_limit_is_not_mislabeled_as_provider_quota():
    wrapped = RuntimeError("private-wrapper-message")
    wrapped.error = ExecutionError("llm_call_limit", "limit", 429)
    assert failure_for(wrapped) == ("llm_call_limit", {})


def test_http_transport_timeout_has_an_explicit_provider_category():
    import httpx2

    reason, metadata = failure_for(httpx2.ReadTimeout("secret-never-log"))
    assert reason == "provider_timeout"
    assert metadata == {"exception_type": "ReadTimeout"}
