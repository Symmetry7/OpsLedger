import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.execution.operations import ExecutionService
from app.main import create_app


@pytest.fixture
def execution_client(engine, runtime):
    app = create_app(Settings(_env_file=None), engine, execution_clock=runtime.now)
    app.state.execution_service = ExecutionService(runtime)
    with TestClient(app) as client:
        yield client


def credentials(client, account="ACC-004"):
    response = client.post("/api/sessions", json={"account_id": account})
    assert response.status_code == 201
    data = response.json()
    read = {"Authorization": f"Bearer {data['session_token']}"}
    human = {**read, "X-Human-Approval-Token": data["human_approval_token"]}
    return data, read, human


def proposed(client, read, order="ORD-0004", reason="return"):
    response = client.post(
        "/api/refund-proposals",
        headers=read,
        json={
            "order_id": order,
            "reason": reason,
            "merchandise_condition": "unused",
        },
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_complete_api_flow_and_refresh(execution_client):
    client = execution_client
    creds, read, human = credentials(client)
    proposal = proposed(client, read)
    approval_url = f"/api/approvals/{proposal['approval_id']}"
    assert client.get(approval_url, headers=read).json()["status"] == "pending"
    assert (
        client.post(
            approval_url + "/approve",
            headers=human,
            json={
                "proposal_id": proposal["proposal_id"],
                "confirmed": True,
                "inspection_confirmed": True,
            },
        ).json()["status"]
        == "approved"
    )
    args = {
        "approved_operation_id": proposal["operation_id"],
        "idempotency_key": proposal["idempotency_key"],
    }
    response = client.post("/api/refund-executions", headers=read, json=args)
    assert response.status_code == 200 and response.json()["receipt"]["amount_minor"] == 23749
    assert client.post("/api/refund-executions", headers=read, json=args).json() == response.json()
    refunds = client.get("/api/refunds?order_id=ORD-0004").json()
    assert len(refunds) == 1 and refunds[0]["amount_minor"] == 23749
    assert (
        client.get("/api/orders/ORD-0004").json()["verified_facts"]["refunds"][0]["amount_minor"]
        == 23749
    )
    status_url = f"/api/operations/{proposal['operation_id']}"
    assert client.get(status_url, headers=read).json()["phase"] == "succeeded"
    trace = client.get(status_url + "/trace?limit=2", headers=read).json()
    assert len(trace["events"]) == 2 and trace["next_sequence"] == 2
    page = client.get(status_url + "/trace?after_sequence=2&limit=200", headers=read).json()
    assert page["events"][0]["details"]["sequence"] == 3
    assert page["next_sequence"] is None
    assert creds["session_token"] not in str(trace) and creds["human_approval_token"] not in str(
        page
    )


def test_approval_requires_separate_human_capability(execution_client):
    client = execution_client
    creds, read, human = credentials(client)
    proposal = proposed(client, read)
    path = f"/api/approvals/{proposal['approval_id']}/approve"
    body = {"proposal_id": proposal["proposal_id"], "confirmed": True, "inspection_confirmed": True}
    assert client.post(path, headers=read, json=body).status_code == 403
    assert (
        client.post(
            path, headers={**read, "X-Human-Approval-Token": creds["session_token"]}, json=body
        ).status_code
        == 403
    )
    assert client.post(path, headers=human, json={**body, "confirmed": False}).status_code == 409
    assert (
        client.post(path, headers=human, json={**body, "inspection_confirmed": False}).status_code
        == 409
    )
    assert (
        client.get(f"/api/approvals/{proposal['approval_id']}", headers=read).json()["status"]
        == "pending"
    )


def test_unrelated_session_cannot_view_approve_or_execute(execution_client):
    client = execution_client
    _, read, _ = credentials(client)
    proposal = proposed(client, read)
    _, other, other_human = credentials(client)
    approval_url = f"/api/approvals/{proposal['approval_id']}"
    operation_url = f"/api/operations/{proposal['operation_id']}"
    for path in [approval_url, operation_url, operation_url + "/trace"]:
        assert client.get(path, headers=other).status_code == 404
    assert (
        client.post(
            approval_url + "/approve",
            headers=other_human,
            json={
                "proposal_id": proposal["proposal_id"],
                "confirmed": True,
                "inspection_confirmed": True,
            },
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/refund-executions",
            headers=other,
            json={
                "approved_operation_id": proposal["operation_id"],
                "idempotency_key": proposal["idempotency_key"],
            },
        ).status_code
        == 404
    )


@pytest.mark.parametrize(
    "method,path,body",
    [
        ("get", "/api/sessions/current", None),
        ("get", "/api/approvals/missing", None),
        ("get", "/api/operations/missing", None),
        ("get", "/api/operations/missing/trace", None),
        ("post", "/api/refund-proposals", {"order_id": "ORD-0004", "reason": "return"}),
        (
            "post",
            "/api/refund-executions",
            {"approved_operation_id": "missing", "idempotency_key": "a" * 32},
        ),
        ("post", "/api/approvals/missing/approve", {"proposal_id": "missing", "confirmed": True}),
        ("post", "/api/approvals/missing/reject", {"proposal_id": "missing", "confirmed": True}),
        ("put", "/api/sessions/chaos", {"enabled": True, "confirmed": True}),
    ],
)
def test_protected_endpoints_require_capabilities(execution_client, method, path, body):
    response = execution_client.request(method, path, **({"json": body} if body else {}))
    assert response.status_code in {401, 403}


@pytest.mark.parametrize(
    "path,body",
    [
        ("/api/refund-proposals", {"order_id": "ORD-0004", "reason": "return", "amount_minor": 1}),
        (
            "/api/refund-proposals",
            {"order_id": "ORD-0004", "reason": "return", "requested_on": "2026-12-30"},
        ),
        (
            "/api/refund-proposals",
            {"order_id": "ORD-0004", "reason": "return", "verified_defective": True},
        ),
        ("/api/refund-executions", {"approved_operation_id": "missing", "idempotency_key": 1}),
        (
            "/api/refund-executions",
            {"approved_operation_id": "missing", "idempotency_key": "a" * 32, "approved": True},
        ),
        (
            "/api/refund-executions",
            {
                "approved_operation_id": "missing",
                "idempotency_key": "a" * 32,
                "amount_minor": 100000,
            },
        ),
    ],
)
def test_api_rejects_client_financial_authority(execution_client, path, body):
    _, read, _ = credentials(execution_client)
    assert execution_client.post(path, headers=read, json=body).status_code == 422


def test_rejection_is_terminal_until_new_proposal(execution_client):
    client = execution_client
    _, read, human = credentials(client)
    proposal = proposed(client, read)
    path = f"/api/approvals/{proposal['approval_id']}/reject"
    assert (
        client.post(
            path, headers=human, json={"proposal_id": proposal["proposal_id"], "confirmed": True}
        ).json()["status"]
        == "rejected"
    )
    assert (
        client.post(
            "/api/refund-executions",
            headers=read,
            json={
                "approved_operation_id": proposal["operation_id"],
                "idempotency_key": proposal["idempotency_key"],
            },
        ).status_code
        == 409
    )
    replacement = proposed(client, read)
    assert replacement["revision"] == 2 and replacement["operation_id"] == proposal["operation_id"]


def test_chaos_toggle_and_actual_partial_recovery(execution_client):
    client = execution_client
    _, read, human = credentials(client)
    assert (
        client.post(
            "/api/refund-proposals",
            headers=read,
            json={
                "order_id": "ORD-CHAOS-TIMEOUT",
                "reason": "chaos_recovery",
            },
        ).status_code
        == 409
    )
    body = {"enabled": True, "profile": "recover", "confirmed": True}
    assert client.put("/api/sessions/chaos", headers=read, json=body).status_code == 403
    assert (
        client.put("/api/sessions/chaos", headers=human, json=body).json()["chaos_enabled"] is True
    )
    proposal = proposed(client, read, "ORD-CHAOS-TIMEOUT", "chaos_recovery")
    assert "POL-RECOVERY@1.0#REC-01" in proposal["policy_citations"]
    client.post(
        f"/api/approvals/{proposal['approval_id']}/approve",
        headers=human,
        json={
            "proposal_id": proposal["proposal_id"],
            "confirmed": True,
        },
    )
    result = client.post(
        "/api/refund-executions",
        headers=read,
        json={
            "approved_operation_id": proposal["operation_id"],
            "idempotency_key": proposal["idempotency_key"],
        },
    ).json()
    assert result["status"] == "recovered" and result["receipt"]["amount_minor"] == 2999
    assert client.get("/api/orders/ORD-CHAOS-TIMEOUT").json()["status"] == "cancelled"
    assert len(client.get("/api/refunds?order_id=ORD-CHAOS-TIMEOUT").json()) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"enabled": "true", "confirmed": True},
        {"enabled": True, "confirmed": 1},
        {"enabled": True, "profile": "execute_python", "confirmed": True},
        {"enabled": True, "confirmed": True, "order_id": "ORD-0004"},
    ],
)
def test_invalid_chaos_configuration(execution_client, body):
    _, _, human = credentials(execution_client)
    assert execution_client.put("/api/sessions/chaos", headers=human, json=body).status_code == 422


def test_review_is_read_only_and_rejection_creates_a_fresh_revision(execution_client):
    client = execution_client
    identity, read, human = credentials(client)
    path = f"/api/conversations/{identity['conversation_id']}"
    request = {"order_id": "ORD-0004", "reason": "return", "merchandise_condition": "unused"}
    quote = client.post(path + "/refund-quote", headers=read, json=request).json()
    assert quote["financial"]["eligible_refund_minor"] == 23749
    assert client.get(path, headers=read).json()["current_proposal"] is None
    assert client.get("/api/refunds?order_id=ORD-0004").json() == []
    first = client.post(path + "/refund-review", headers=read, json=quote_body(quote)).json()
    assert first["snapshot"]["order_id"] == "ORD-0004"
    assert (
        client.get(path, headers=read).json()["current_proposal"]["proposal_id"]
        == first["proposal_id"]
    )
    other, second_read, _ = credentials(client)
    other_path = f"/api/conversations/{other['conversation_id']}"
    assert (
        client.post(other_path + "/refund-quote", headers=second_read, json=request).status_code
        == 409
    )
    approval = f"/api/approvals/{first['approval_id']}"
    body = {"proposal_id": first["proposal_id"], "confirmed": True}
    assert client.post(approval + "/reject", headers=human, json=body).status_code == 200

    refreshed = client.post(other_path + "/refund-quote", headers=second_read, json=request).json()
    second = client.post(
        other_path + "/refund-review", headers=second_read, json=quote_body(refreshed)
    ).json()
    assert first["operation_id"] == second["operation_id"]
    assert first["idempotency_key"] != second["idempotency_key"]
    assert second["revision"] == first["revision"] + 1
    assert client.get(approval, headers=read).status_code == 404
    assert client.get(path, headers=read).json()["current_proposal"] is None
    assert client.post(approval + "/approve", headers=human, json=body).status_code == 404
    assert client.get("/api/refunds?order_id=ORD-0004").json() == []


def quote_body(quote):
    return {"request": quote["request"], "quote_reference": quote["quote_reference"]}


def test_expired_review_can_be_requoted_but_its_version_cannot_be_approved(
    execution_client, runtime
):
    client = execution_client
    _, first_read, first_human = credentials(client)
    first = proposed(client, first_read)
    runtime.sleeper(16 * 60)
    other, read, human = credentials(client)
    path = f"/api/conversations/{other['conversation_id']}"
    req = {"order_id": "ORD-0004", "reason": "return", "merchandise_condition": "unused"}
    quote = client.post(path + "/refund-quote", headers=read, json=req).json()
    stale = quote_body(quote) | {"quote_reference": "0" * 64}
    assert client.post(path + "/refund-review", headers=read, json=stale).status_code == 409
    second = client.post(path + "/refund-review", headers=read, json=quote_body(quote)).json()
    assert second["revision"] == 2 and second["operation_id"] == first["operation_id"]
    approval = f"/api/approvals/{first['approval_id']}/approve"
    body = {"proposal_id": first["proposal_id"], "confirmed": True, "inspection_confirmed": True}
    assert client.post(approval, headers=first_human, json=body).status_code == 404
    assert client.post(approval, headers=human, json=body).status_code == 409

    operation = f"/api/operations/{second['operation_id']}"
    assert not client.get(operation, headers=read).json()["can_resume"]
    assert (
        client.post(
            operation + "/resume", headers=read, json={"proposal_id": second["proposal_id"]}
        ).status_code
        == 409
    )
    body["proposal_id"] = second["proposal_id"]
    assert client.post(approval, headers=human, json=body).status_code == 200
    assert client.get(operation, headers=read).json()["can_resume"]
    recovered = client.post(
        operation + "/resume", headers=read, json={"proposal_id": second["proposal_id"]}
    ).json()
    assert recovered["receipt"]["amount_minor"] == 23749
    assert client.get(operation, headers=read).json()["outcome"] == recovered
    assert (
        client.post(
            operation + "/resume", headers=read, json={"proposal_id": second["proposal_id"]}
        ).json()
        == recovered
    )
    assert client.get(path, headers=read).json()["receipts"] == [recovered["receipt"]]


def test_rich_order_ledger_is_bounded_to_the_ticket_account(execution_client):
    client = execution_client
    identity, read, _ = credentials(client, "ACC-004")
    path = f"/api/conversations/{identity['conversation_id']}/orders"
    assert client.get(path).status_code == 401
    _, different, _ = credentials(client, "ACC-009")
    assert client.get(path, headers=different).status_code == 404
    rows = client.get(path + "?limit=1", headers=read).json()
    assert [row["id"] for row in rows] == ["ORD-0004"]
    assert rows[0]["shipment_status"] == "delivered"
    assert rows[0]["refund_amount_minor"] is None
    assert client.get(path + "?q=ORD-0009", headers=read).json() == []
