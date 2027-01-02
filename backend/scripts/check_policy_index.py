"""Read-only policy embedding inventory. Never migrates, indexes or loads a model."""

import json

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.config import Settings
from app.db import make_engine
from app.policies.embedding import MODEL_ID, MODEL_REVISION
from app.policies.models import PolicyEmbedding
from app.policies.postgres import content_hash
from app.policies.service import PolicyKnowledgeBase


def inspect_index(engine):
    if engine.dialect.name != "postgresql":
        return {"status": "requires_postgresql"}
    expected = {chunk.citation: content_hash(chunk) for chunk in PolicyKnowledgeBase().chunks}
    with Session(engine) as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        if db.scalar(text("SELECT to_regclass('policy_embeddings')")) is None:
            return {"status": "missing_table", "expected_sections": len(expected), "writes": 0}
        rows = db.execute(
            select(
                PolicyEmbedding.citation,
                PolicyEmbedding.content_hash,
                PolicyEmbedding.model_id,
                PolicyEmbedding.model_revision,
                func.vector_dims(PolicyEmbedding.embedding).label("dimensions"),
            )
        ).all()
        existing = {row.citation: row for row in rows}
        missing = set(expected) - set(existing)
        outdated = sum(
            row.content_hash != expected[citation]
            or row.model_id != MODEL_ID
            or row.model_revision != MODEL_REVISION
            or row.dimensions != 384
            for citation, row in existing.items()
            if citation in expected
        )
        obsolete = set(existing) - set(expected)
        return {
            "status": "ready" if not (missing or outdated or obsolete) else "needs_sync",
            "expected_sections": len(expected),
            "stored_sections": len(existing),
            "missing": len(missing),
            "outdated": outdated,
            "obsolete": len(obsolete),
            "writes": 0,
        }


def main():
    engine = None
    try:
        engine = make_engine(Settings().database_url)
        report = inspect_index(engine)
    except Exception as error:
        report = {"status": "unavailable", "error_type": type(error).__name__, "writes": 0}
    finally:
        if engine is not None:
            engine.dispose()
    print(json.dumps(report))
    return 0 if report["status"] == "ready" else 1


if __name__ == "__main__":
    raise SystemExit(main())
