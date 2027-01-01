"""New multi-turn/classifier regressions use explicitly scripted ADK responses."""

from fastapi.testclient import TestClient

from app.agent.models import AgentState
from app.evals.cases import eligibility, lookup
from tests.test_agent_security import application, credentials, send
from tests.test_order_status import business_snapshot


def test_tracking_return_and_explanation_keep_sql_context(engine, session):
    plans = [
        [lookup("ORD-0004"), eligibility("ORD-0004")],
        [lookup("ORD-0004"), ("explain_refund", {})],
    ]
    with TestClient(application(engine, plans)) as client:
        identity, headers = credentials(client)
        assert send(client, identity, headers, "Track ORD0004").json()["model_usage"] == []
        proposal = send(client, identity, headers, "Can I return it? It is unused.").json()
        assert proposal["status"] == "approval_required"
        before = business_snapshot(engine)
        answer = send(client, identity, headers, "Why am I receiving less money?").json()
        assert answer["status"] == "answered"
        assert "INR 12.50" in answer["assistant_response"]
        assert "INR 237.49" in answer["assistant_response"]
        assert "[POL-ADDENDUM@1.0#ADD-01]" in answer["assistant_response"]
        assert answer["approval_proposal"] is None
        assert business_snapshot(engine) == before
        session.expire_all()
        assert (
            session.get(AgentState, identity["conversation_id"]).last_intent == "refund_eligibility"
        )


def test_classifier_never_invents_a_product_or_account(engine, session):
    plan = [
        (
            "classify_request",
            {
                "intent": "order_tracking",
                "language": "hinglish",
                "product_query": "Mechanical keyboard",
            },
        )
    ]
    with TestClient(application(engine, [plan])) as client:
        identity, headers = credentials(client, "ACC-004")
        result = send(client, identity, headers, "mujhe mera mechanicla keyboard dikhao").json()
        assert result["status"] == "clarification"
        assert result["approval_proposal"] is None
        assert "ORD-0001" not in result["assistant_response"]
