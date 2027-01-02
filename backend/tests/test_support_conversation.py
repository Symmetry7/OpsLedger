import pytest
from fastapi.testclient import TestClient

from app.models import AuditEvent
from tests.test_agent_security import application, credentials, send


def test_refund_timeline_uses_receipt_without_inference(engine, session):
    with TestClient(application(engine, [])) as client:
        identity, headers = credentials(client, "ACC-009")
        assert send(client, identity, headers, "Track ORD0009").json()["status"] == "answered"
        turn = send(client, identity, headers, "Mera refund kab aayega?").json()
        assert turn["status"] == "answered"
        assert "89.99" in turn["assistant_response"]
        assert turn["model_usage"] == []
        fresh = client.get(
            f"/api/conversations/{identity['conversation_id']}", headers=headers
        ).json()
        assert fresh["active_order_id"] == "ORD-0009"
        assert fresh["latest_response"]["run_id"] == turn["run_id"]


def test_first_contact_can_supply_order_after_request(engine, session):
    with TestClient(application(engine, [])) as client:
        response = client.post("/api/sessions/support")
        assert response.status_code == 201
        identity = response.json()
        headers = {"Authorization": "Bearer " + identity["session_token"]}
        first = send(client, identity, headers, "Can I return an unused item from my order?").json()
        assert first["status"] == "clarification"
        scoped = client.post(
            "/api/sessions/support/order", headers=headers, json={"order_id": "ORD-0004"}
        )
        assert scoped.json()["conversation_id"] == identity["conversation_id"]
        second = send(client, identity, headers, "ord 0004").json()
        assert second["status"] == "answered"
        assert second["approval_proposal"] is None
        assert "237.49" in second["assistant_response"]
        fresh = client.get(
            f"/api/conversations/{identity['conversation_id']}", headers=headers
        ).json()
        assert fresh["active_order_id"] == "ORD-0004"
        assert fresh["latest_response"]["run_id"] == second["run_id"]


def test_authorized_switch_expires_pending_quote_and_never_crosses_scope(engine, session):
    with TestClient(application(engine, [])) as client:
        identity, headers = credentials(client)
        send(client, identity, headers, "Track ORD0004")
        send(client, identity, headers, "Can I return it? It is unused.")
        proposal = send(client, identity, headers, "Review the refund.").json()["approval_proposal"]
        assert proposal["status"] == "pending"
        send(client, identity, headers, "Track ORD0028")
        fresh = client.get(
            f"/api/conversations/{identity['conversation_id']}", headers=headers
        ).json()
        assert fresh["active_order_id"] == "ORD-0028"
        assert fresh["current_proposal"] is None
        path = f"/api/approvals/{proposal['approval_id']}"
        assert client.get(path, headers=headers).json()["status"] == "expired"
        assert (
            "EUR 89.99"
            not in send(client, identity, headers, "Refund status for ORD0009").json()[
                "assistant_response"
            ]
        )
        assert (
            client.post(
                "/api/sessions/support/order", headers=headers, json={"order_id": "ORD-0009"}
            ).status_code
            == 409
        )


def test_unresolved_approved_refund_survives_a_chat_turn(engine, session):
    with TestClient(application(engine, [])) as client:
        identity, headers = credentials(client)
        send(client, identity, headers, "Track ORD0004")
        send(client, identity, headers, "Can I return it? It is unused.")
        proposal = send(client, identity, headers, "Review the refund.").json()["approval_proposal"]
        path = f"/api/approvals/{proposal['approval_id']}"
        approved = client.post(
            path + "/approve",
            headers={**headers, "X-Human-Approval-Token": identity["human_approval_token"]},
            json={
                "proposal_id": proposal["proposal_id"],
                "confirmed": True,
                "inspection_confirmed": True,
            },
        )
        assert approved.status_code == 200
        assert send(client, identity, headers, "Track ORD0028").status_code == 409
        assert client.get(path, headers=headers).json()["status"] == "approved"
        completed = client.post(
            "/api/refund-executions",
            headers=headers,
            json={
                "approved_operation_id": proposal["operation_id"],
                "idempotency_key": proposal["idempotency_key"],
            },
        )
        assert completed.status_code == 200
        assert completed.json()["receipt"]["amount_minor"] == 23749
        assert send(client, identity, headers, "Track ORD0028").status_code == 200


def test_first_contact_resolution_requires_the_synthetic_seed(engine, session):
    session.delete(session.get(AuditEvent, "AUD-SEED-V1"))
    session.commit()
    with TestClient(application(engine, [])) as client:
        identity = client.post("/api/sessions/support").json()
        headers = {"Authorization": "Bearer " + identity["session_token"]}
        response = client.post(
            "/api/sessions/support/order", headers=headers, json={"order_id": "ORD-0004"}
        )
        assert response.status_code == 404
        assert client.get("/api/sessions/current", headers=headers).json()["account_id"] is None


def test_condition_correction_expires_a_pending_proposal(engine, session):
    with TestClient(application(engine, [])) as client:
        identity, headers = credentials(client)
        send(client, identity, headers, "Track ORD0004")
        send(client, identity, headers, "Can I return it? It is unused.")
        proposal = send(client, identity, headers, "Review the refund.").json()["approval_proposal"]
        corrected = send(client, identity, headers, "Can I return it? It is used.").json()
        assert corrected["approval_proposal"] is None
        path = f"/api/approvals/{proposal['approval_id']}"
        assert client.get(path, headers=headers).json()["status"] == "expired"


@pytest.mark.parametrize(
    "question",
    [
        "Kya main ORD0004 ko return kar sakta hoon? Item unused hai.",
        "Main ORD 0004 return kar sakti hoon? Item unused hai.",
    ],
)
def test_hinglish_return_question_is_a_readonly_quote_without_inference(engine, session, question):
    from sqlalchemy import func, select

    from app.execution.models import RefundProposal
    from app.models import Refund

    with TestClient(application(engine, [])) as client:
        identity, headers = credentials(client)
        before = session.scalar(select(func.count()).select_from(Refund))
        result = send(client, identity, headers, question).json()
        assert result["status"] == "answered"
        assert result["approval_proposal"] is None
        assert result["model_usage"] == []
        assert "237.49" in result["assistant_response"]
        assert session.scalar(select(func.count()).select_from(RefundProposal)) == 0
        assert session.scalar(select(func.count()).select_from(Refund)) == before
