import json
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.agent.models import AgentRun, AgentState
from app.models import IdempotencyRecord, Message, Refund


def test_demo_metadata_has_actual_seed_accounts_presets_and_no_secrets(client, session):
    body = client.get("/api/ui/metadata").json()
    assert len(body["accounts"]) == 12
    assert len(body["presets"]) == 4
    assert body["retrieval_modes"] == ["vector", "hybrid"]  # Explicit offline retrieval double.
    assert body["posthog_status"] == "disabled"
    assert body["posthog_delivery_verified"] is False
    assert {p["order_id"] for p in body["presets"] if p["chaos"]} == {
        "ORD-CHAOS-503",
        "ORD-CHAOS-TIMEOUT",
    }
    for preset in body["presets"]:
        order = client.get(f"/api/orders/{preset['order_id']}").json()
        assert preset["account_id"] == order["account_id"]
    assert "api_key" not in json.dumps(body)


def test_ledger_has_verified_states_and_only_a_non_authorizing_key_digest(client, session):
    result = client.get("/api/ui/refund-ledger").json()
    assert len(result) == 8
    keys = set(session.scalars(select(IdempotencyRecord.key)))
    for row in result:
        assert row["approval_state"] == "approved"
        assert row["execution_status"] == "succeeded"
        assert row["recovery_phase"] is None
        assert row["idempotency_status"] == "completed"
        assert len(row["idempotency_reference"]) == 16
        assert row["idempotency_reference"] not in keys
        assert type(row["amount_minor"]) is int
    assert client.get("/api/ui/refund-ledger?limit=2&offset=2").json() == result[2:4]
    assert session.scalar(select(func.count()).select_from(Refund)) == 8


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1"])
def test_ledger_pagination_validation(client, query):
    assert client.get("/api/ui/refund-ledger?" + query).status_code == 422


def test_evidence_preserves_actual_quota_and_mock_qualifications(client):
    body = client.get("/api/ui/evidence").json()
    offline, live = body["evaluations"]
    assert (offline["passed"], offline["total"], offline["source"]) == (15, 15, "deterministic")
    assert (live["passed"], live["infrastructure_failed"], live["blocked"]) == (5, 1, 1)
    assert live["complete_suite"] is False
    assert body["model_usage"]["provider_reported_cost_usd"] is None
    assert [r["passed"] for r in body["retrieval"]] == [16, 15, 18]


def test_active_progress_is_scoped_and_expires_with_the_chat_lease(client, session):
    identity = client.post("/api/sessions", json={"account_id": "ACC-004"}).json()
    headers = {"Authorization": "Bearer " + identity["session_token"]}
    runtime = client.app.state.execution_service.runtime
    state = AgentState(
        conversation_id=identity["conversation_id"],
        lease_token="test-lease",
        lease_until=runtime.now() + timedelta(minutes=1),
    )
    session.add(state)
    session.add(
        AgentRun(
            id="AR-progress",
            conversation_id=identity["conversation_id"],
            request_id="progress-request",
            request_digest="a" * 64,
            reserved_tokens=0,
            charged_tokens=0,
            created_at=runtime.now(),
            events=[{"type": "tool.started", "tool": "lookup_order"}],
        )
    )
    session.commit()
    path = f"/api/conversations/{identity['conversation_id']}"
    first = client.get(path, headers=headers).json()
    assert first["active_run"]["events"] == [{"type": "tool.started", "tool": "lookup_order"}]
    assert first["latest_response"] is None
    other = client.post("/api/sessions", json={"account_id": "ACC-004"}).json()
    assert (
        client.get(path, headers={"Authorization": "Bearer " + other["session_token"]}).status_code
        == 404
    )
    state.lease_until = runtime.now() - timedelta(seconds=1)
    session.commit()
    assert client.get(path, headers=headers).json()["active_run"] is None
    assert session.scalar(select(func.count()).select_from(Message)) == 8
