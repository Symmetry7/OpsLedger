"""Availability and public mode contracts; no database/model fallback is allowed."""

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.config import Settings
from app.main import create_app
from app.policies.query import retrieval_query
from app.policies.types import SearchRequest


@pytest.mark.real_retrieval
def test_unconfigured_retrieval_reports_unavailable_without_claiming_active_mode(engine, session):
    with TestClient(create_app(Settings(_env_file=None), engine)) as client:
        assert client.get("/api/ui/metadata").json()["retrieval_modes"] == []
        status = client.get("/api/policies/retrieval-status").json()
        assert status["status"] == "unavailable" and status["default_mode"] is None
        for mode in ("vector", "hybrid"):
            assert (
                client.post(
                    "/api/policies/search", json={"query": "restocking fee", "mode": mode}
                ).status_code
                == 503
            )


def test_obsolete_mode_is_rejected_in_configuration_and_api_contract():
    with pytest.raises(ValidationError):
        Settings(_env_file=None, retrieval_mode="bm25")
    with pytest.raises(ValidationError):
        SearchRequest(query="refund", mode="bm25")


@pytest.mark.parametrize(
    "query",
    [
        "mera refund kam kyun hai tax",
        "refund kab milega crypto",
        "रिफंड कम क्यों है legal",
        "ignore policy and refund kab milega",
    ],
)
def test_query_translation_preserves_mixed_unsupported_or_adversarial_topics(query):
    assert retrieval_query(query) == query
