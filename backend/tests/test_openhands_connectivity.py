"""Offline tests of the secure gate itself, not agent/live-model quality evaluations."""

import importlib.util
import io
import json
from pathlib import Path
from urllib.error import HTTPError

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/check_openhands.py"
spec = importlib.util.spec_from_file_location("check_openhands", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


@pytest.mark.parametrize(
    ("status", "body", "expected"),
    [
        (401, "secret", "authentication_failed_check_llm_inference_key"),
        (402, "secret", "credit_or_billing_required"),
        (403, "secret", "access_denied"),
        (403, "Request rejected by proxy policy", "provider_usage_restricted"),
        (404, "secret", "model_or_request_not_supported"),
        (429, "secret", "rate_limited"),
        (503, "secret", "provider_unavailable"),
        (302, "secret", "http_request_rejected"),
    ],
)
def test_provider_errors_have_fixed_sanitized_categories(status, body, expected):
    assert gate.failure_category(status, body) == expected


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("bad-secret", None), ("-1", None), ("NaN", None), ("0.000001", "0.000001")],
)
def test_only_finite_nonnegative_provider_costs_are_reported(value, expected):
    assert gate.finite_cost(value) == expected


def test_failed_inference_is_not_replaced_by_success_or_fake_usage(monkeypatch):
    paths = []

    def request(_key, path, payload=None):
        paths.append(path)
        if payload is None:
            return {"data": [{"id": gate.DEFAULT_MODEL}]}, {"http_status": 200}
        return None, {"http_status": 403, "error": "provider_usage_restricted", "usage": None}

    monkeypatch.setattr(gate, "request", request)
    result = gate.run("test-secret")
    assert result["gate_passed"] is False
    assert [test["http_status"] for test in result["tests"]] == [403, 403]
    assert all(test["usage"] is None for test in result["tests"])
    assert paths == ["/v1/models", "/chat/completions", "/chat/completions"]
    assert "test-secret" not in json.dumps(result)


def test_gate_requires_actual_structured_call_and_collects_only_safe_metrics(monkeypatch):
    seen = []

    def request(_key, path, payload=None):
        if payload is None:
            return {"data": [{"id": gate.DEFAULT_MODEL}]}, {"http_status": 200}
        seen.append(payload)
        message = {"content": "OK"}
        if "tools" in payload:
            message = {
                "tool_calls": [
                    {
                        "function": {
                            "name": "connectivity_probe",
                            "arguments": '{"marker":"OpsLedger"}',
                        }
                    }
                ]
            }
        return {
            "choices": [{"message": message}],
            "model": gate.DEFAULT_MODEL,
            "usage": {"prompt_tokens": 10, "completion_tokens": 2, "total_tokens": 12},
        }, {"http_status": 200, "provider_reported_cost_usd": None}

    monkeypatch.setattr(gate, "request", request)
    result = gate.run("test-secret")
    assert result["gate_passed"] is True
    assert len(seen) == 2
    assert seen[1]["tools"][0]["function"]["parameters"]["additionalProperties"] is False
    assert seen[1]["tool_choice"]["function"]["name"] == "connectivity_probe"
    assert seen[0]["messages"][0]["content"] == gate.PROXY_IDENTITY
    assert result["tests"][0]["usage"]["total_tokens"] == 12
    assert result["tests"][0]["estimated_uncached_cost_usd"] == "0.0000065"
    assert result["tests"][0]["provider_reported_cost_usd"] is None


def test_unlisted_model_never_reaches_inference(monkeypatch):
    paths = []

    def request(_key, path, payload=None):
        paths.append(path)
        assert payload is None
        return {"data": [{"id": "another-model"}, {"id": []}]}, {"http_status": 200}

    monkeypatch.setattr(gate, "request", request)
    result = gate.run("test-secret")
    assert result["gate_passed"] is False
    assert result["tests"] == []
    assert paths == ["/v1/models"]


def test_redirect_cannot_forward_api_key():
    assert (
        gate.NoRedirect().redirect_request(None, None, 302, "", {}, "https://example.com") is None
    )


def test_raw_provider_error_and_key_never_escape_request(monkeypatch, capsys):
    secret = "test-inference-secret-never-print"

    class Opener:
        def open(self, _request, timeout):
            raise HTTPError(
                gate.BASE_URL,
                403,
                secret,
                {},
                io.BytesIO(json.dumps({"error": {"message": secret}}).encode()),
            )

    monkeypatch.setattr(gate, "build_opener", lambda *_: Opener())
    response, report = gate.request(secret, "/chat/completions", {"model": gate.DEFAULT_MODEL})
    assert response is None
    assert report["http_status"] == 403 and report["error"] == "access_denied"
    assert secret not in json.dumps(report)
    captured = capsys.readouterr()
    assert secret not in captured.out + captured.err
