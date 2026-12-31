"""Bounded OpenHands connectivity gate. Never prints credentials or raw provider bodies.

Run from the checkout: .venv/Scripts/python.exe backend/scripts/check_openhands.py
Uses LLM_API_KEY from the environment, local .env, or a getpass prompt, in that order.
No application database is opened and the diagnostic tool has no side effects.
"""

import argparse
import getpass
import json
import os
import re
import sys
import time
from decimal import Decimal, InvalidOperation
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[2]
# Official SDK routing: OpenHands/software-agent-sdk,
# commit de083aaac0ffa744f25bca5ff09adcd10b892a57,
# openhands-sdk/openhands/sdk/llm/utils/openhands_provider.py. LiteLLM documents the
# OpenAI-compatible /chat/completions route. No alternative host is tried automatically.
BASE_URL = "https://llm-proxy.app.all-hands.dev"
DEFAULT_MODEL = "gpt-5-mini-2025-08-07"
SAFE_MODEL = re.compile(r"[A-Za-z0-9._:/-]{1,128}\Z")
SYSTEM = "You are OpsLedger, a fictional e-commerce support operations assistant."
# The official SDK's _apply_proxy_system_identity supplies this protocol prefix before
# task-specific instructions. Keep OpsLedger's narrower tools/rules in their own message.
PROXY_IDENTITY = (
    "You are OpenHands agent, a helpful AI assistant that can interact"
    " with a computer to solve tasks."
)


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Do not forward an inference credential to a redirected host.
        return None


def failure_category(status, body):
    """Classify locally; never return arbitrary server text, headers, or request data."""
    normalized = body.lower()
    if status == 401:
        return "authentication_failed_check_llm_inference_key"
    if status == 403:
        if "proxy policy" in normalized or (
            "openhands" in normalized
            and any(token in normalized for token in ("only", "policy", "agent", "identity"))
        ):
            return "provider_usage_restricted"
        return "access_denied"
    if status == 402:
        return "credit_or_billing_required"
    if status == 429:
        return "rate_limited"
    if status in {400, 404, 422}:
        return "model_or_request_not_supported"
    return "provider_unavailable" if status >= 500 else "http_request_rejected"


def request(key, path, payload=None, *, timeout=25):
    started = time.perf_counter()
    data = json.dumps(payload).encode() if payload is not None else None
    req = Request(
        BASE_URL + path,
        data=data,
        headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"},
    )
    try:
        with build_opener(NoRedirect()).open(req, timeout=timeout) as response:
            result = json.loads(response.read(2_000_000))
            cost = response.headers.get("x-litellm-response-cost")
        return result, {
            "http_status": 200,
            "latency_ms": round((time.perf_counter() - started) * 1000, 3),
            "provider_reported_cost_usd": finite_cost(cost),
        }
    except HTTPError as error:
        body = error.read(65_536).decode("utf-8", errors="replace")
        category, status = failure_category(error.code, body), error.code
    except (OSError, URLError, TimeoutError):
        category, status = "network_or_timeout", None
    except (ValueError, TypeError):
        category, status = "invalid_provider_response", None
    return None, {
        "http_status": status,
        "latency_ms": round((time.perf_counter() - started) * 1000, 3),
        "error": category,
        "usage": None,
        "provider_reported_cost_usd": None,
    }


def finite_cost(value):
    try:
        number = Decimal(value) if value is not None else None
        return str(number) if number is not None and number.is_finite() and number >= 0 else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def metrics(result, report):
    usage = result.get("usage") or {}
    report["usage"] = {
        name: value if type(value := usage.get(name)) is int and value >= 0 else None
        for name in ("prompt_tokens", "completion_tokens", "total_tokens")
    }
    model = result.get("model")
    report["response_model"] = (
        model if isinstance(model, str) and SAFE_MODEL.fullmatch(model) else None
    )
    # Official OpenHands published uncached token rates, reviewed 2026-12-30. This is
    # an estimate, never a claim of billed cost, and only for this exact model.
    if (
        report["requested_model"] == DEFAULT_MODEL
        and report["usage"]["prompt_tokens"] is not None
        and report["usage"]["completion_tokens"] is not None
    ):
        report["estimated_uncached_cost_usd"] = str(
            (
                Decimal(report["usage"]["prompt_tokens"]) * Decimal("0.25")
                + Decimal(report["usage"]["completion_tokens"]) * Decimal("2.00")
            )
            / Decimal(1_000_000)
        )
    else:
        report["estimated_uncached_cost_usd"] = None


def run(key, model=DEFAULT_MODEL):
    catalog, discovery = request(key, "/v1/models")
    identifiers = {
        item["id"]
        for item in (catalog or {}).get("data", [])
        if isinstance(item, dict) and isinstance(item.get("id"), str)
    }
    available = model in identifiers
    report = {
        "provider": "OpenHands",
        "base_url": BASE_URL,
        "requested_model": model,
        "discovery": discovery,
        "listed_for_account": available,
        "tests": [],
        "gate_passed": False,
    }
    if not available:
        report["blocker"] = "model_not_verified_in_account_catalog"
        return report
    for kind in ("minimal_inference", "structured_tool_call"):
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": PROXY_IDENTITY},
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": "Reply with exactly OK."},
            ],
        }
        payload["max_completion_tokens" if model.startswith("gpt-") else "max_tokens"] = 128
        if kind == "structured_tool_call":
            payload["messages"][-1]["content"] = "Call connectivity_probe with marker OpsLedger."
            payload["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": "connectivity_probe",
                        "description": "Diagnostic marker; no database or financial effects.",
                        "parameters": {
                            "type": "object",
                            "properties": {"marker": {"type": "string", "enum": ["OpsLedger"]}},
                            "required": ["marker"],
                            "additionalProperties": False,
                        },
                    },
                }
            ]
            payload["tool_choice"] = {
                "type": "function",
                "function": {"name": "connectivity_probe"},
            }
        result, observation = request(key, "/chat/completions", payload)
        observation.update(test=kind, requested_model=model, passed=False)
        if result is not None:
            metrics(result, observation)
            try:
                message = result["choices"][0]["message"]
                if kind == "minimal_inference":
                    observation["passed"] = message.get("content", "").strip() == "OK"
                else:
                    calls = message.get("tool_calls") or []
                    observation["passed"] = (
                        len(calls) == 1
                        and calls[0]["function"]["name"] == "connectivity_probe"
                        and json.loads(calls[0]["function"]["arguments"]) == {"marker": "OpsLedger"}
                    )
            except (KeyError, IndexError, TypeError, ValueError, AttributeError):
                observation["error"] = "invalid_structured_response"
        report["tests"].append(observation)
    report["gate_passed"] = all(test["passed"] for test in report["tests"])
    if not report["gate_passed"]:
        report["blocker"] = "inference_or_tool_calling_not_verified"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--output", type=Path, help="Write only the sanitized JSON report")
    parser.add_argument("--no-prompt", action="store_true")
    args = parser.parse_args()
    if not SAFE_MODEL.fullmatch(args.model):
        parser.error("Invalid model identifier")
    key = os.getenv("LLM_API_KEY") or dotenv_values(ROOT / ".env").get("LLM_API_KEY")
    if not key and not args.no_prompt and sys.stdin.isatty():
        key = getpass.getpass("OpenHands LLM inference key (hidden): ")
    if not key:
        print(json.dumps({"gate_passed": False, "blocker": "llm_inference_key_missing"}))
        return 1
    report = run(key, args.model)
    serialized = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(serialized + "\n", encoding="utf-8")
    print(serialized)
    return 0 if report["gate_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
