"""Release regressions; scripted inference is not a claim about live model quality."""

import pytest
from sqlalchemy import func, select

from app.agent.models import AgentRun
from app.evals.cases import eligibility, lookup, search
from app.evals.runner import evaluate, failure_classification
from app.models import Message, Refund
from tests.test_agent_security import application, credentials, send


def test_policy_only_addendum_question_keeps_exact_citation_without_proposal(engine, session):
    from fastapi.testclient import TestClient

    with TestClient(
        application(engine, [[lookup("ORD-0004"), search("restocking fee")]])
    ) as client:
        identity, headers = credentials(client)
        result = send(client, identity, headers, "Which restocking fee applies to ORD-0004?").json()
        assert result["status"] == "answered"
        assert "[POL-ADDENDUM@1.0#ADD-01]" in result["assistant_response"]
        assert result["approval_proposal"] is None
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


def test_lookup_rejection_can_recover_without_bypassing_per_turn_verification(engine, session):
    from fastapi.testclient import TestClient

    plans = [
        [eligibility("ORD-0004"), lookup("ORD-0004"), eligibility("ORD-0004")],
    ]
    with TestClient(application(engine, plans)) as client:
        identity, headers = credentials(client)
        assert send(client, identity, headers, "Look up ORD-0004").json()["model_usage"] == []
        result = send(client, identity, headers, "Return it unused").json()
        assert result["status"] == "approval_required"
        assert result["approval_proposal"]["financial"]["eligible_refund_minor"] == 23749
        events = client.get(result["trace_reference"], headers=headers).json()["events"]
        assert any(e.get("reason_code") == "lookup_required" for e in events)
        assert [e["tool"] for e in events if e["type"] == "tool.completed"] == [
            "lookup_order",
            "check_refund_eligibility",
        ]
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


def test_history_is_scoped_paginated_and_recovers_current_proposal_without_writes(engine, session):
    from fastapi.testclient import TestClient

    with TestClient(
        application(engine, [[lookup("ORD-0004"), eligibility("ORD-0004")], []])
    ) as client:
        identity, headers = credentials(client)
        path = f"/api/conversations/{identity['conversation_id']}"
        assert client.get(path, headers=headers).json()["messages"] == []
        result = send(client, identity, headers, "Return unused ORD-0004").json()
        send(client, identity, headers, "Show the current request")
        before = session.scalar(select(func.count()).select_from(Message))
        first = client.get(path, headers=headers, params={"limit": 1}).json()
        assert [m["sequence"] for m in first["messages"]] == [1]
        assert first["next_sequence"] == 1
        second = client.get(path, headers=headers, params={"after_sequence": 1}).json()
        assert [m["sequence"] for m in second["messages"]] == [2, 3, 4]
        assert second["next_sequence"] is None
        assert (
            second["current_proposal"]["proposal_id"] == result["approval_proposal"]["proposal_id"]
        )
        assert second["latest_response"]["run_id"] != result["run_id"]
        assert second["active_order_id"] == "ORD-0004"
        assert session.scalar(select(func.count()).select_from(Message)) == before
        assert client.get(path).status_code == 401
        other, other_headers = credentials(client)
        assert other["conversation_id"] != identity["conversation_id"]
        assert client.get(path, headers=other_headers).status_code == 404
        for params in ({"limit": 0}, {"limit": 101}, {"after_sequence": -1}):
            assert client.get(path, headers=headers, params=params).status_code == 422
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


def test_history_does_not_treat_an_unfinished_json_null_response_as_completed(engine, session):
    from datetime import UTC, datetime

    from fastapi.testclient import TestClient

    with TestClient(application(engine, [])) as client:
        identity, headers = credentials(client)
        session.add(
            AgentRun(
                id="AR-unfinished",
                conversation_id=identity["conversation_id"],
                request_id="unfinished-request",
                request_digest="a" * 64,
                reserved_tokens=0,
                charged_tokens=0,
                created_at=datetime(2026, 12, 30, 10, tzinfo=UTC),
            )
        )
        session.commit()
        result = client.get(f"/api/conversations/{identity['conversation_id']}", headers=headers)
        assert result.status_code == 200
        assert result.json()["latest_response"] is None


@pytest.mark.parametrize(
    "result, expected",
    [
        ({"passed": True}, "passed"),
        ({"passed": False, "error_codes": ["provider_quota_exceeded"]}, "infrastructure_failure"),
        ({"passed": False, "error_codes": ["provider_timeout"]}, "infrastructure_failure"),
        ({"passed": False, "error_codes": ["llm_call_limit"]}, "execution_failure"),
        ({"passed": False, "error_codes": []}, "correctness_failure"),
        ({"passed": False, "blocked": "provider_access_or_quota_failure"}, "blocked"),
    ],
)
def test_failure_classification_preserves_failed_outcomes(result, expected):
    before = dict(result)
    assert failure_classification(result) == expected
    assert result == before


@pytest.mark.parametrize("selected", [[], ["missing-case"], ["conflict-de", "conflict-de"]])
def test_eval_selection_rejects_unknown_or_duplicate_cases(selected):
    with pytest.raises(ValueError, match="unique existing"):
        evaluate(case_ids=selected)


def test_selected_live_gate_stops_after_quota_without_changing_assertions(monkeypatch):
    from app.config import Settings

    settings = Settings(
        _env_file=None, google_api_key="synthetic-test-key", llm_model="gemini-test"
    )
    monkeypatch.setattr("app.evals.runner.Settings", lambda: settings)
    calls = []

    def unavailable(case, *args):
        calls.append(case["id"])
        return {
            "case_id": case["id"],
            "category": case["category"],
            "passed": False,
            "error_codes": ["provider_quota_exceeded"],
            "llm_calls": 1,
            "checks": [{"name": "status", "passed": False}],
        }

    monkeypatch.setattr("app.evals.runner.run_case", unavailable)
    result = evaluate(mode="live", case_ids=["conflict-addendum", "memory-change-order"])
    assert calls == ["conflict-addendum"]
    assert result["passed"] == 0 and result["total"] == 2
    assert result["complete_mandatory_suite"] is False
    assert result["cases"][0]["checks"] == [{"name": "status", "passed": False}]
    assert result["classifications"] == {"infrastructure_failure": 1, "blocked": 1}
