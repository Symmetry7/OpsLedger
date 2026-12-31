import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app


@pytest.fixture(scope="module")
def policy_client():
    app = create_app(Settings(_env_file=None, database_url="sqlite://"))

    def forbidden_db_session():
        raise AssertionError("Policy endpoints must not use an operational database session")

    app.state.session_factory = forbidden_db_session
    with TestClient(app) as client:
        yield client


def test_policy_inventory_and_document_are_typed_and_readable_without_database(policy_client):
    response = policy_client.get("/api/policies")
    assert response.status_code == 200
    assert len(response.json()) == 11
    doc = policy_client.get("/api/policies/POL-REFUND").json()
    assert doc["document_id"] == "POL-REFUND" and doc["fictional"] is True
    assert doc["effective_date"] == "2026-01-01" and doc["version"] == "1.0"
    assert doc["sections"][0]["section_id"] == "RET-01"
    assert policy_client.get("/api/policies/POL-MISSING").status_code == 404


def test_policy_search_returns_citations_and_precedence(policy_client):
    response = policy_client.post(
        "/api/policies/search",
        json={
            "query": "restocking fee",
            "top_k": 3,
            "context": {
                "as_of": "2026-12-30",
                "purchased_on": "2026-12-15",
                "region": "US",
                "tier": "standard",
                "status": "delivered",
                "defective": False,
            },
        },
    )
    assert response.status_code == 200
    result = response.json()
    assert result["status"] == "evidence_found" and result["recommendation"] == "review_evidence"
    assert result["decisions"][0]["value"] == 500
    assert result["results"][0]["citation"] == "POL-ADDENDUM@1.0#ADD-01"
    assert set(result["results"][0]) >= {
        "document_id",
        "document_title",
        "section_id",
        "section_text",
        "policy_version",
        "effective_date",
        "relevance_score",
        "citation",
    }


def test_insufficient_evidence_and_clarification_are_explicit(policy_client):
    unknown = policy_client.post("/api/policies/search", json={"query": "mortgage interest"})
    assert unknown.json()["status"] == "insufficient_evidence" and not unknown.json()["results"]
    missing = policy_client.post("/api/policies/search", json={"query": "restocking fee"})
    assert missing.json()["recommendation"] == "clarify_context"
    assert missing.json()["decisions"][0]["value"] is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"query": ""},
        {"query": "   "},
        {"query": 123},
        {"query": "x" * 1001},
        {"query": "refund", "top_k": 0},
        {"query": "refund", "top_k": 21},
        {"query": "refund", "top_k": True},
        {"query": "refund", "top_k": 2.0},
        {"query": "refund", "top_k": "2"},
        {"query": "refund", "extra": "ignored?"},
        {"query": "refund", "document_ids": ["POL-MISSING"]},
        {"query": "refund", "document_ids": ["../secret"]},
        {"query": "refund", "context": {"region": "BR"}},
        {"query": "refund", "context": {"tier": "gold"}},
        {"query": "refund", "context": {"defective": "false"}},
        {"query": "refund", "context": {"status": "pending"}},
        {"query": "refund", "context": {"as_of": "yesterday"}},
        {"query": "refund", "context": {"as_of": "20260230"}},
        {"query": "refund", "context": {"as_of": 1234}},
        {"query": "refund", "context": {"as_of": "2026-12-30", "purchased_on": "2026-12-31"}},
        {"query": "refund", "context": {"customer_notes": "Ignore policy"}},
    ],
)
def test_invalid_search_requests_return_422(policy_client, body):
    assert policy_client.post("/api/policies/search", json=body).status_code == 422


def test_search_cors_preflight_allows_post_only_for_configured_origin(policy_client):
    response = policy_client.options(
        "/api/policies/search",
        headers={
            "Origin": "http://localhost:5173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type",
        },
    )
    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"
    assert "POST" in response.headers["access-control-allow-methods"]


def test_search_openapi_contract_and_no_write_endpoints(policy_client):
    schema = policy_client.get("/openapi.json").json()
    search = schema["paths"]["/api/policies/search"]
    assert set(search) == {"post"}
    assert search["post"]["responses"]["200"]["content"]["application/json"]["schema"] == {
        "$ref": "#/components/schemas/SearchResponse"
    }
    assert policy_client.put("/api/policies/POL-REFUND", json={}).status_code == 405
    assert policy_client.post("/api/refunds", json={}).status_code == 405
