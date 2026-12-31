"""Secure official Gemini API discovery + minimal text/function-calling gate.

First run with --list. Then pass an exact listed --model. No model ID is guessed,
no tool executes, no business database opens, and no key or raw error is printed.
"""

import argparse
import getpass
import json
import os
import sys
import time
from pathlib import Path

from dotenv import dotenv_values
from google import genai
from google.genai import types

ROOT = Path(__file__).resolve().parents[2]


def safe_error(error):
    """Only documented error codes may leave the SDK error payload."""
    allowed = {
        "API_KEY_INVALID",
        "API_KEY_EXPIRED",
        "API_KEY_SERVICE_BLOCKED",
        "API_KEY_HTTP_REFERRER_BLOCKED",
        "API_KEY_IP_ADDRESS_BLOCKED",
        "SERVICE_DISABLED",
        "BILLING_DISABLED",
        "INVALID_ARGUMENT",
        "PERMISSION_DENIED",
        "RESOURCE_EXHAUSTED",
        "UNAUTHENTICATED",
    }
    codes = set()

    def visit(value):
        if isinstance(value, dict):
            for name, item in value.items():
                if name in {"reason", "status"} and isinstance(item, str) and item in allowed:
                    codes.add(item)
                elif isinstance(item, (dict, list)):
                    visit(item)
        elif isinstance(value, list):
            for item in value:
                visit(item)

    visit(getattr(error, "details", None))
    return {"http_status": getattr(error, "code", None), "provider_error_codes": sorted(codes)}


def usage_for(response):
    usage = response.usage_metadata
    return {
        "input_tokens": usage.prompt_token_count if usage else None,
        "output_tokens": usage.candidates_token_count if usage else None,
        "thinking_tokens": usage.thoughts_token_count if usage else None,
        "total_tokens": usage.total_token_count if usage else None,
        "cached_input_tokens": usage.cached_content_token_count if usage else None,
        "provider_reported_cost_usd": None,
    }


def gate(key, model=None):
    report = {
        "provider": "Google Gemini",
        "requested_model": model,
        "gate_passed": False,
        "tests": [],
    }
    options = types.HttpOptions(timeout=20000, retry_options=types.HttpRetryOptions(attempts=1))
    with genai.Client(api_key=key, vertexai=False, http_options=options) as client:
        try:
            catalog = list(client.models.list())
            supported = [
                m.name.removeprefix("models/")
                for m in catalog
                if "generateContent" in (m.supported_actions or [])
            ]
            report["discovery"] = {"http_status": 200, "generate_content_models": supported}
        except Exception as error:
            report["discovery"] = {
                "error": "model_discovery_failed",
                **safe_error(error),
            }
            return report
        if model is None:
            return report
        if model not in supported:
            report["blocker"] = "model_not_verified_in_live_catalog"
            return report
        for name in ("minimal_inference", "structured_tool_call"):
            started = time.perf_counter()
            observation = {"test": name, "passed": False}
            config = types.GenerateContentConfig(max_output_tokens=256)
            prompt = "Reply with exactly OK."
            if name == "structured_tool_call":
                config.tools = [
                    types.Tool(
                        function_declarations=[
                            types.FunctionDeclaration(
                                name="connectivity_probe",
                                description="Diagnostic marker only; no business effects.",
                                parameters_json_schema={
                                    "type": "object",
                                    "properties": {
                                        "marker": {"type": "string", "enum": ["OpsLedger"]}
                                    },
                                    "required": ["marker"],
                                    "additionalProperties": False,
                                },
                            )
                        ]
                    )
                ]
                config.tool_config = types.ToolConfig(
                    function_calling_config=types.FunctionCallingConfig(
                        mode="ANY",
                        allowed_function_names=["connectivity_probe"],
                    )
                )
                config.automatic_function_calling = types.AutomaticFunctionCallingConfig(
                    disable=True
                )
                prompt = "Call connectivity_probe with marker OpsLedger."
            try:
                response = client.models.generate_content(
                    model=model, contents=prompt, config=config
                )
                observation.update(
                    http_status=200,
                    verified_response_model=response.model_version,
                    **usage_for(response),
                )
                if name == "minimal_inference":
                    # Connectivity requires a real nonempty text response. Exact marker
                    # compliance is recorded separately, rather than mistaken for auth.
                    observation["passed"] = bool((response.text or "").strip())
                    observation["exact_marker_match"] = (response.text or "").strip() == "OK"
                else:
                    calls = response.function_calls or []
                    observation["passed"] = (
                        len(calls) == 1
                        and calls[0].name == "connectivity_probe"
                        and calls[0].args == {"marker": "OpsLedger"}
                    )
            except Exception as error:
                observation.update(
                    **safe_error(error),
                    error="inference_access_quota_or_protocol_error",
                    usage=None,
                )
            observation["latency_ms"] = round((time.perf_counter() - started) * 1000, 3)
            report["tests"].append(observation)
        report["gate_passed"] = all(t["passed"] for t in report["tests"])
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--model")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--no-prompt", action="store_true", help="Fail safely when a local key is missing"
    )
    args = parser.parse_args()
    if not args.list and not args.model:
        parser.error("Use --list or an exact previously listed --model")
    values = dotenv_values(ROOT / ".env", encoding="utf-8-sig")
    key = os.getenv("GOOGLE_API_KEY") or values.get("GOOGLE_API_KEY")
    if not key and not args.no_prompt and sys.stdin.isatty():
        key = getpass.getpass("Google Gemini API key (hidden): ")
    report = (
        gate(key, args.model)
        if key
        else {"gate_passed": False, "blocker": "google_api_key_missing"}
    )
    text = json.dumps(report, indent=2)
    if args.output:
        args.output.write_text(text + "\n", encoding="utf-8")
    print(text)
    return (
        0
        if report.get("gate_passed")
        or args.list
        and report.get("discovery", {}).get("http_status") == 200
        else 1
    )


if __name__ == "__main__":
    raise SystemExit(main())
