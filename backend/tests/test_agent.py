from datetime import UTC, datetime

from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.config import Settings
from app.evals.mock_provider import ScriptedModel
from app.main import create_app
from app.models import Refund


def test_adk_tools_create_proposal_without_refunding(engine, session):
    inputs = []
    app = create_app(
        Settings(_env_file=None),
        engine,
        execution_clock=lambda: datetime(2026, 12, 30, 10, tzinfo=UTC),
        agent_model_factory=lambda: ScriptedModel(
            [
                ("lookup_order", {"order_id": "ORD-0004"}),
                (
                    "check_refund_eligibility",
                    {"order_id": "ORD-0004", "reason": "return", "merchandise_condition": "unused"},
                ),
            ],
            inputs,
        ),
    )
    with TestClient(app) as client:
        credentials = client.post("/api/sessions", json={"account_id": "ACC-004"}).json()
        headers = {"Authorization": "Bearer " + credentials["session_token"]}
        response = client.post(
            f"/api/conversations/{credentials['conversation_id']}/chat",
            headers=headers,
            json={"message": "Return unused ORD-0004", "request_id": "smoke-turn-1"},
        )
        assert response.status_code == 200, response.text
        body = response.json()
        assert body["status"] == "approval_required", body
        assert body["approval_proposal"]["financial"]["eligible_refund_minor"] == 23749
        assert "999999" not in body["assistant_response"]
        assert "POL-FAKE" not in body["assistant_response"]
        assert len(body["model_usage"]) == 3
        trace = client.get(body["trace_reference"], headers=headers).json()
        assert [e["tool"] for e in trace["events"] if e["type"] == "tool.completed"] == [
            "lookup_order",
            "check_refund_eligibility",
        ]
        assert "customer_notes.text" not in str(inputs)
    assert session.scalar(select(func.count()).select_from(Refund)) == 8
