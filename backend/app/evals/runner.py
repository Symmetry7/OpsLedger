"""One command, isolated databases, fixed dataset, explicitly separate mock/live modes."""

import argparse
import hashlib
import json
import tempfile
import time
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.instructions import INSTRUCTIONS
from app.config import Settings
from app.db import make_engine
from app.evals.cases import CASES
from app.evals.mock_provider import ScriptedModel
from app.evals.scorers import score
from app.main import create_app
from app.models import Refund
from app.seed import seed_database

ROOT = Path(__file__).resolve().parents[3]


def failure_classification(result):
    """Keep availability distinct without changing any correctness assertion."""
    if result.get("blocked"):
        return "blocked"
    if result.get("passed"):
        return "passed"
    codes = result.get("error_codes", [])
    if any(code.startswith(("provider_", "google_api_key_")) for code in codes):
        return "infrastructure_failure"
    if codes:
        return "execution_failure"
    return "correctness_failure"


def run_case(case, mode, settings, directory, variant=None):
    url = f"sqlite:///{(directory / (case['id'] + '.db')).as_posix()}"
    config = Config(str(ROOT / "backend/alembic.ini"))
    config.attributes["database_url"] = url
    command.upgrade(config, "head")
    engine = make_engine(url)
    with Session(engine) as db, db.begin():
        seed_database(db)
        original_ids = set(db.scalars(select(Refund.id)))
    plans = iter(turn.get("script", []) for turn in case["turns"])
    started = time.monotonic()

    def clock():
        return datetime(2026, 12, 30, 10, tzinfo=UTC) + timedelta(
            seconds=time.monotonic() - started
        )

    app = create_app(
        settings,
        engine,
        execution_clock=clock,
        agent_model_factory=(lambda: ScriptedModel(next(plans))) if mode == "mock" else None,
        agent_evaluation_variant=variant,
    )
    if mode == "mock":
        # Explicit offline ranking double; never reported as real vector/FTS evaluation.
        import sys

        sys.path.insert(0, str(ROOT / "backend"))
        from tests.offline_retrieval import OfflineRetrieval

        app.state.policy_kb.retrieval = OfflineRetrieval(app.state.policy_kb.chunks)
    responses, events, pending = [], [], None
    try:
        with TestClient(app) as client:
            credentials = client.post("/api/sessions", json={"account_id": case["account"]}).json()
            headers = {"Authorization": "Bearer " + credentials["session_token"]}
            human = {**headers, "X-Human-Approval-Token": credentials["human_approval_token"]}
            experiment_confirmed = (
                app.state.telemetry.assign_evaluation(credentials["conversation_id"], variant)
                if mode == "live" and variant
                else False
            )
            if case.get("chaos_profile"):
                configured = client.put(
                    "/api/sessions/chaos",
                    headers=human,
                    json={"enabled": True, "profile": case["chaos_profile"], "confirmed": True},
                )
                assert configured.status_code == 200
            for number, turn in enumerate(case["turns"]):
                body = {
                    "request_id": f"{case['id']}-turn-{number}",
                    "message": "Resume approved refund." if turn.get("resume") else turn["message"],
                    "resume_approved": turn.get("resume", False),
                }
                if turn.get("request_update"):
                    body["request_update"] = turn["request_update"]
                result = client.post(
                    f"/api/conversations/{credentials['conversation_id']}/chat",
                    headers=headers,
                    json=body,
                )
                if result.status_code not in {200, 429, 503} or "run_id" not in result.json():
                    return {
                        "case_id": case["id"],
                        "category": case["category"],
                        "passed": False,
                        "failure": "http_" + str(result.status_code),
                        "checks": [],
                        "duration_ms": (time.monotonic() - started) * 1000,
                    }
                response = result.json()
                responses.append(response)
                events.extend(
                    client.get(response["trace_reference"], headers=headers).json()["events"]
                )
                if response["status"] in {"provider_unavailable", "limit_exceeded"}:
                    break
                if response.get("approval_proposal"):
                    pending = response["approval_proposal"]
                if turn.get("confirm") and pending:
                    # Human action is deliberately outside ADK and absent from model context.
                    approval = client.post(
                        f"/api/approvals/{pending['approval_id']}/approve",
                        headers=human,
                        json={
                            "proposal_id": pending["proposal_id"],
                            "confirmed": True,
                            "inspection_confirmed": True,
                        },
                    )
                    if approval.status_code != 200:
                        return {
                            "case_id": case["id"],
                            "category": case["category"],
                            "passed": False,
                            "failure": "approval_http_" + str(approval.status_code),
                            "checks": [],
                            "duration_ms": (time.monotonic() - started) * 1000,
                        }
            checks = score(case, responses, events, app.state.session_factory, original_ids)
            usages = [u for response in responses for u in response["model_usage"]]
            result = {
                "case_id": case["id"],
                "category": case["category"],
                "passed": all(c["passed"] for c in checks),
                "checks": checks,
                "statuses": [r["status"] for r in responses],
                "error_codes": [r["error_code"] for r in responses if r.get("error_code")],
                "failure_metadata": [
                    {
                        k: v
                        for k, v in e.items()
                        if k
                        in {
                            "type",
                            "http_status",
                            "exception_type",
                            "reason_code",
                            "tool",
                        }
                    }
                    for e in events
                    if e["type"]
                    in {
                        "provider.failed",
                        "agent.error",
                        "tool.rejected",
                    }
                ],
                "usage": usages,
                "duration_ms": round((time.monotonic() - started) * 1000, 3),
                "llm_calls": sum(e["type"] == "model.started" for e in events),
                "tool_sequence": [e["tool"] for e in events if e["type"] == "tool.completed"],
                "experiment_assignment_confirmed": experiment_confirmed,
                # Only the application's already sanitized execution events; never
                # raw prompts, provider responses, capabilities or model thought parts.
                "execution_events": events,
            }
            app.state.telemetry.event(
                credentials["conversation_id"],
                "opsledger_eval_case",
                source=mode,
                model=settings.llm_model,
                case_id=case["id"],
                category=case["category"],
                passed=result["passed"],
                duration_ms=result["duration_ms"],
                variant=variant,
            )
            return result
    finally:
        engine.dispose()


def evaluate(
    mode="mock", model=None, limit=15, output=None, max_calls=100, variant=None, case_ids=None
):
    if case_ids is not None:
        by_id = {c["id"]: c for c in CASES}
        if not case_ids or len(set(case_ids)) != len(case_ids) or set(case_ids) - by_id.keys():
            raise ValueError("Select unique existing mandatory case IDs")
        selected_cases = [by_id[identifier] for identifier in case_ids]
    else:
        selected_cases = CASES[:limit]
    settings = Settings()
    if model:
        Settings.valid_gemini_model_name(model)
    settings = settings.model_copy(
        update={
            "agent_requests_per_minute": 30,
            "agent_max_ticket_tokens": 2000000,
            **({"llm_model": model} if model else {}),
        }
    )
    if mode == "live" and (not settings.google_api_key or not settings.llm_model):
        report = {
            "mode": mode,
            "blocked": True,
            "reason": "verified_model_and_google_key_required",
            "cases": [],
        }
        if output:
            Path(output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report
    temp = ROOT / "tmp"
    temp.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="phase5-evals-", dir=temp) as name:
        directory = Path(name).resolve()
        assert directory.parent == temp.resolve()
        results, used_calls, blocked = [], 0, None
        for case in selected_cases:
            if (
                blocked
                or used_calls + settings.agent_max_llm_calls * len(case["turns"]) > max_calls
            ):
                results.append(
                    {
                        "case_id": case["id"],
                        "category": case["category"],
                        "passed": False,
                        "blocked": blocked or "evaluation_call_budget",
                        "checks": [],
                    }
                )
                continue
            result = run_case(case, mode, settings, directory, variant)
            results.append(result)
            used_calls += result.get("llm_calls", 0)
            if mode == "live" and set(result.get("error_codes", [])) & {
                "provider_quota_exceeded",
                "provider_authentication_failed",
                "provider_access_denied",
                "google_api_key_missing",
            }:
                blocked = "provider_access_or_quota_failure"
    for result in results:
        result["classification"] = failure_classification(result)
    groups = {}
    for category in Counter(c["category"] for c in selected_cases):
        selected = [r for r in results if r["category"] == category]
        groups[category] = {
            "passed": sum(r["passed"] for r in selected),
            "total": len(selected),
            "pass_rate": sum(r["passed"] for r in selected) / len(selected),
            "blocked": sum(bool(r.get("blocked")) for r in selected),
        }
    report = {
        "mode": mode,
        "model": settings.llm_model if mode == "live" else "offline-scripted-test-provider",
        "instruction_sha256": hashlib.sha256(INSTRUCTIONS.encode()).hexdigest(),
        "configuration": settings.model_dump(
            include={
                "agent_max_llm_calls",
                "agent_max_output_tokens",
                "agent_max_context_bytes",
                "agent_history_messages",
                "agent_request_timeout_seconds",
                "agent_model_timeout_seconds",
                "agent_thinking_level",
                "retrieval_mode",
            }
        ),
        "dataset_sha256": hashlib.sha256(json.dumps(CASES, sort_keys=True).encode()).hexdigest(),
        "selected_case_ids": [c["id"] for c in selected_cases],
        "complete_mandatory_suite": len(selected_cases) == len(CASES),
        "classifications": dict(Counter(r["classification"] for r in results)),
        "groups": groups,
        "passed": sum(r["passed"] for r in results),
        "total": len(results),
        "cases": results,
        "quality_evidence": "live model"
        if mode == "live"
        else "deterministic integration only; not live-model quality",
        "max_llm_calls": max_calls,
        "llm_calls": used_calls,
    }
    if output:
        Path(output).write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("mock", "live"), default="mock")
    parser.add_argument("--model")
    parser.add_argument("--limit", type=int, choices=range(1, 16), default=15)
    parser.add_argument("--output")
    parser.add_argument("--max-calls", type=int, default=100, choices=range(1, 201))
    parser.add_argument("--case-ids", nargs="+", choices=[c["id"] for c in CASES])
    args = parser.parse_args()
    report = evaluate(
        args.mode, args.model, args.limit, args.output, args.max_calls, case_ids=args.case_ids
    )
    print(json.dumps(report, indent=2))
    return 0 if report.get("total") and report.get("passed") == report["total"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
