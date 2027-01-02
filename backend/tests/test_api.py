import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.db import make_engine
from app.main import create_app
from app.seed import CHAOS_LOOKUP_ORDER_ID, CHAOS_REFUND_ORDER_ID, INJECTION_NOTES


def test_health_checks(client):
    assert client.get("/health").json() == {"status": "ok", "database": "ok"}
    assert client.get("/health/live").json() == {"status": "alive"}


def test_readiness_fails_before_migration_without_exposing_connection_details(tmp_path):
    engine = make_engine(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")
    try:
        with TestClient(create_app(Settings(_env_file=None), engine)) as client:
            response = client.get("/health")
            assert response.status_code == 503
            assert response.json() == {
                "detail": "Database is unavailable or migrations are missing"
            }
            assert client.get("/health/live").status_code == 200
    finally:
        engine.dispose()


def test_orders_pagination_filter_and_integer_money(client):
    response = client.get("/api/orders")
    assert response.status_code == 200
    orders = response.json()
    assert len(orders) == 40
    assert [o["id"] for o in orders] == sorted(o["id"] for o in orders)
    assert all(type(o["total_minor"]) is int for o in orders)
    assert client.get("/api/orders?limit=2&offset=2").json() == orders[2:4]
    delivered = client.get("/api/orders?status=delivered").json()
    assert delivered and all(o["status"] == "delivered" for o in delivered)
    assert client.get("/api/orders?offset=1000").json() == []


def test_order_detail_contains_related_resources_without_email(client):
    response = client.get("/api/orders/ORD-0003")
    assert response.status_code == 200
    order = response.json()
    assert order["account"]["id"] == order["account_id"]
    assert "email" not in order["account"]
    assert order["shipments"][0]["order_id"] == order["id"]
    assert order["refunds"][0]["order_id"] == order["id"]
    assert order["purchased_at"].endswith("Z")


@pytest.mark.parametrize(
    "resource,identity",
    [
        ("shipments", "SHP-0003"),
        ("refunds", "REF-0003"),
    ],
)
def test_related_resources_list_filter_and_detail(client, resource, identity):
    response = client.get(f"/api/{resource}?order_id=ORD-0003")
    assert response.status_code == 200
    records = response.json()
    assert len(records) == 1 and records[0]["id"] == identity
    assert client.get(f"/api/{resource}/{identity}").json() == records[0]
    assert client.get(f"/api/{resource}?order_id=missing").json() == []


@pytest.mark.parametrize("resource", ["orders", "shipments", "refunds"])
def test_missing_resources_return_404(client, resource):
    assert client.get(f"/api/{resource}/missing").status_code == 404


@pytest.mark.parametrize("query", ["limit=0", "limit=101", "offset=-1", "offset=100001"])
@pytest.mark.parametrize("resource", ["orders", "shipments", "refunds"])
def test_invalid_pagination_returns_422(client, resource, query):
    assert client.get(f"/api/{resource}?{query}").status_code == 422


def test_invalid_order_status_returns_422(client):
    assert client.get("/api/orders?status=imaginary").status_code == 422


@pytest.mark.parametrize("order_id", [CHAOS_LOOKUP_ORDER_ID, CHAOS_REFUND_ORDER_ID])
def test_chaos_fixtures_are_readable_without_executing_failures(client, order_id):
    assert client.get(f"/api/orders/{order_id}").status_code == 200


def test_injection_notes_are_returned_literally(client):
    assert client.get("/api/orders/ORD-0011").json()["customer_notes"] == INJECTION_NOTES[0]


def test_api_exposes_no_mutation_routes(client):
    schema = client.get("/openapi.json").json()
    allowed_writes = {
        "/api/policies/search": "post",
        "/api/refund-eligibility": "post",
        "/api/sessions": "post",
        "/api/sessions/support": "post",
        "/api/sessions/support/order": "post",
        "/api/sessions/chaos": "put",
        "/api/refund-proposals": "post",
        "/api/approvals/{approval_id}/approve": "post",
        "/api/approvals/{approval_id}/reject": "post",
        "/api/refund-executions": "post",
        "/api/conversations/{conversation_id}/chat": "post",
        "/api/conversations/{conversation_id}/refund-quote": "post",
        "/api/conversations/{conversation_id}/refund-review": "mixed",
        "/api/operations/{operation_id}/resume": "post",
    }
    assert all(
        set(methods)
        == (
            {"get", "post"}
            if allowed_writes.get(path) == "mixed"
            else {allowed_writes[path]}
            if path in allowed_writes
            else {"get"}
        )
        for path, methods in schema["paths"].items()
    )
    assert client.post("/api/refunds", json={"order_id": "ORD-0001"}).status_code == 405


def test_cors_only_allows_configured_origin(client):
    allowed = client.get("/health", headers={"Origin": "http://localhost:5173"})
    assert allowed.headers["access-control-allow-origin"] == "http://localhost:5173"
    denied = client.get("/health", headers={"Origin": "https://untrusted.example"})
    assert "access-control-allow-origin" not in denied.headers
