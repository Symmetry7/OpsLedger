"""Real pgvector/ONNX integration. Requires the authorized isolated *_test database.

SQLite skips this module honestly. No mocked embedding or keyword replacement is
used here. conftest creates and removes only a random schema in the test database.
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.main import create_app
from app.policies.embedding import MODEL_REVISION, RetrievalUnavailable, local_model
from app.policies.models import PolicyEmbedding
from app.policies.postgres import PostgresRetrieval, synchronize
from app.policies.service import PolicyKnowledgeBase
from app.policies.types import PolicyContext, SearchRequest

pytestmark = pytest.mark.real_retrieval


def test_real_pgvector_lifecycle_fts_rrf_integrity_and_failure_reporting(engine, session):
    if engine.dialect.name != "postgresql":
        pytest.skip("Real PostgreSQL/pgvector integration requires isolated TEST_DATABASE_URL")
    assert engine.url.database.endswith("_test")
    kb = PolicyKnowledgeBase()
    settings = Settings(_env_file=None)
    encoder = local_model(settings.embedding_model_dir)
    assert synchronize(engine, kb.chunks, encoder)["indexed"] == 33
    assert synchronize(engine, kb.chunks, encoder)["indexed"] == 0
    retrieval = PostgresRetrieval(engine, kb.chunks, None, encoder=encoder)
    kb.retrieval = retrieval
    with engine.connect() as connection:
        assert connection.execute(
            text("SELECT DISTINCT vector_dims(embedding) FROM policy_embeddings")
        ).scalars().all() == [384]
    context = PolicyContext(
        as_of="2026-12-30",
        purchased_on="2026-12-15",
        region="IN",
        tier="premium",
        status="delivered",
        defective=False,
    )
    for mode in ("vector", "hybrid"):
        result = kb.search(SearchRequest(query="restocking fee", mode=mode, context=context))
        assert result.status == "evidence_found"
        assert "POL-ADDENDUM@1.0#ADD-01" in {h.citation for h in result.results}
        assert "POL-REFUND@1.0#RET-02" not in {h.citation for h in result.results}
        assert all(
            h.section_text == next(c.section_text for c in kb.chunks if c.citation == h.citation)
            for h in result.results
        )
    semantic, keyword = retrieval.scores("restocking fee", "hybrid")
    assert any(v > 0.4 for v in semantic) and any(v > 0 for v in keyword)
    _, vector_keywords = retrieval.scores("restocking fee", "vector")
    assert not any(vector_keywords)  # Vector mode does not execute FTS.
    # Parameterized adversarial text cannot execute SQL or become trusted instructions.
    retrieval.scores("fee'; DROP TABLE orders; --", "hybrid")
    with engine.connect() as connection:
        assert connection.scalar(text("SELECT count(*) FROM orders")) == 40
    app = create_app(settings, engine, policy_retrieval_factory=lambda _engine, _chunks: retrieval)
    with TestClient(app) as client:
        assert client.get("/api/policies/retrieval-status").json()["available_modes"] == [
            "vector",
            "hybrid",
        ]
        # Wrong model revision must fail closed, never claim Hybrid success.
        with Session(engine) as db, db.begin():
            db.get(PolicyEmbedding, kb.chunks[0].citation).model_revision = "wrong-revision"
        assert client.get("/api/policies/retrieval-status").json()["status"] == "unavailable"
        assert (
            client.post(
                "/api/policies/search", json={"query": "restocking fee", "mode": "hybrid"}
            ).status_code
            == 503
        )
        with pytest.raises(RetrievalUnavailable):
            retrieval.scores("refund", "vector")
        assert synchronize(engine, kb.chunks, encoder)["indexed"] == 1
        assert client.get("/api/policies/retrieval-status").json()["status"] == "ready"
    with Session(engine) as db:
        assert set(db.scalars(select(PolicyEmbedding.model_revision))) == {MODEL_REVISION}
