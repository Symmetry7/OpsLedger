from datetime import date

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.tools.order_lookup import lookup_order
from app.tools.schemas import EligibilityResult, LookupOrderInput
from tests.test_tools import snapshot


@pytest.fixture
def eligibility_client(engine, session):
    with TestClient(
        create_app(Settings(_env_file=None), engine, clock=lambda: date(2026, 12, 30))
    ) as client:
        yield client


def test_order_detail_reuses_lookup_facts(eligibility_client, session):
    response = eligibility_client.get("/api/orders/ORD-0001")
    assert response.status_code == 200
    body = response.json()
    facts = lookup_order(session, LookupOrderInput(order_id="ORD-0001")).facts
    assert body["verified_facts"] == facts.model_dump(mode="json")
    assert body["customer_notes_trust"] == "untrusted"


def test_eligibility_api_is_typed_read_only_and_matches_expected(eligibility_client, session):
    before = snapshot(session)
    response = eligibility_client.post(
        "/api/refund-eligibility",
        json={
            "order_id": "ORD-0004",
            "reason": "return",
            "merchandise_condition": "unused",
        },
    )
    assert response.status_code == 200
    result = EligibilityResult.model_validate_json(response.content)
    assert result.status == "eligible"
    # ORD-0004: Premium IN, purchase Dec 15, paid 24999 INR minor units.
    assert result.financial.original_amount_minor == 24999
    assert result.financial.restocking_rate_bps == 500
    assert result.financial.restocking_fee_minor == 1250
    assert result.financial.eligible_refund_minor == 23749
    assert result.financial.currency == "INR"
    assert "POL-ADDENDUM@1.0#ADD-01" in {c.citation for c in result.citations}
    assert snapshot(session) == before
    schema = eligibility_client.get("/openapi.json").json()
    operation = schema["paths"]["/api/refund-eligibility"]["post"]
    assert operation["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/EligibilityResult",
    }


def test_missing_order_is_structured_decision(eligibility_client):
    response = eligibility_client.post(
        "/api/refund-eligibility", json={"order_id": "ORD-9999", "reason": "return"}
    )
    assert response.status_code == 200 and response.json()["status"] == "not_found"
    assert eligibility_client.get("/api/orders/missing").status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"order_id": "ORD-0001"},
        {"order_id": 1, "reason": "return"},
        {"order_id": "ORD-0001", "reason": "refund_all"},
        {"order_id": "ORD-0001", "reason": "return", "amount_minor": 1},
        {"order_id": "ORD-0001", "reason": "return", "verified_defective": True},
        {"order_id": "ORD-0001", "reason": "return", "requested_on": "20261230"},
        {"order_id": "ORD-0001", "reason": "return", "requested_on": "2026-12-30T00:00:00Z"},
        {"order_id": "ORD-0001", "reason": "return", "requested_on": 1798588800},
        {"order_id": "ORD-0001", "reason": "return", "merchandise_condition": 1},
        [],
        None,
    ],
)
def test_api_rejects_invalid_requests(eligibility_client, body):
    assert eligibility_client.post("/api/refund-eligibility", json=body).status_code == 422


def test_future_date_and_unknown_condition_need_evidence(eligibility_client):
    response = eligibility_client.post(
        "/api/refund-eligibility",
        json={
            "order_id": "ORD-0001",
            "reason": "return",
            "requested_on": "2026-12-31",
        },
    )
    assert response.json()["reason_codes"] == ["INVALID_REQUEST_DATE"]
    response = eligibility_client.post(
        "/api/refund-eligibility", json={"order_id": "ORD-0001", "reason": "return"}
    )
    assert response.json()["reason_codes"] == ["MERCHANDISE_CONDITION_REQUIRED"]


def test_api_preserves_history_and_chaos_boundary(eligibility_client):
    for order_id, expected in [
        ("ORD-0008", "ALREADY_REFUNDED"),
        ("ORD-CHAOS-503", "ORDER_NOT_DELIVERED"),
        ("ORD-CHAOS-TIMEOUT", "ORDER_NOT_DELIVERED"),
    ]:
        response = eligibility_client.post(
            "/api/refund-eligibility", json={"order_id": order_id, "reason": "return"}
        )
        assert response.status_code == 200 and response.json()["reason_codes"] == [expected]
