"""Exact pgvector cosine search and independent PostgreSQL FTS, with a pinned corpus.

No request writes or model downloads. SQLite can test ingestion/state but cannot
advertise PostgreSQL search. All SQL values use SQLAlchemy's parameter bindings.
"""

import hashlib
import json
import time
from threading import Lock

import numpy as np
from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.models import utcnow
from app.policies.embedding import MODEL_ID, MODEL_REVISION, RetrievalUnavailable, local_model
from app.policies.models import EMBEDDING_DIMENSIONS, PolicyEmbedding

CANDIDATE_LIMIT = 50  # All 33 current sections fit; keep a bounded candidate set as it grows.


def content_hash(chunk):
    return hashlib.sha256(
        json.dumps(chunk.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()


def content_text(chunk):
    return f"{chunk.document_title}\n{chunk.section_title}\n{chunk.section_text}"


def checked_vector(value):
    vector = np.asarray(value, dtype=np.float32)
    if vector.shape != (EMBEDDING_DIMENSIONS,) or not np.all(np.isfinite(vector)):
        raise RetrievalUnavailable("Embedding output does not match the measured model contract")
    norm = np.linalg.norm(vector)
    if norm <= 0:
        raise RetrievalUnavailable("Embedding output has zero length")
    return (vector / norm).tolist()


def synchronize(engine, chunks, encoder):
    """Explicit release operation; atomic and idempotent. Only this derived table changes."""
    if not chunks or len({c.citation for c in chunks}) != len(chunks):
        raise ValueError("Refusing an empty or duplicate authoritative corpus")
    expected = {c.citation: c for c in chunks}
    with Session(engine) as db, db.begin():
        if engine.dialect.name == "postgresql":
            db.execute(text("LOCK TABLE policy_embeddings IN SHARE ROW EXCLUSIVE MODE"))
        existing = {r.citation: r for r in db.scalars(select(PolicyEmbedding))}
        changed = [
            c
            for c in chunks
            if c.citation not in existing
            or (
                existing[c.citation].content_hash != content_hash(c)
                or existing[c.citation].model_id != MODEL_ID
                or existing[c.citation].model_revision != MODEL_REVISION
            )
        ]
        vectors = list(encoder.embed([content_text(c) for c in changed])) if changed else []
        if len(vectors) != len(changed):
            raise RetrievalUnavailable("Incomplete embedding batch")
        for chunk, vector in zip(changed, vectors, strict=True):
            db.merge(
                PolicyEmbedding(
                    citation=chunk.citation,
                    document_id=chunk.document_id,
                    section_id=chunk.section_id,
                    policy_version=chunk.policy_version,
                    effective_date=chunk.effective_date,
                    content=content_text(chunk),
                    content_hash=content_hash(chunk),
                    model_id=MODEL_ID,
                    model_revision=MODEL_REVISION,
                    embedding=checked_vector(vector),
                    indexed_at=utcnow(),
                )
            )
        removed = sorted(set(existing) - set(expected))
        if removed:
            db.execute(delete(PolicyEmbedding).where(PolicyEmbedding.citation.in_(removed)))
    return {"sections": len(chunks), "indexed": len(changed), "removed": len(removed)}


class PostgresRetrieval:
    source = "postgresql_pgvector"

    def __init__(self, engine, chunks, model_dir, *, encoder=None):
        if engine.dialect.name != "postgresql":
            raise RetrievalUnavailable("Vector and Hybrid RRF require PostgreSQL with pgvector")
        self.engine, self.chunks = engine, chunks
        self.encoder = encoder if encoder is not None else local_model(model_dir)
        self.lock = Lock()  # Bound concurrent ONNX allocations on the free web instance.
        self.last_embedding_ms = 0.0
        self.expected = {c.citation: content_hash(c) for c in chunks}
        with Session(engine) as db:
            self.validate(db)
        with self.lock:
            checked_vector(next(iter(self.encoder.embed(["policy readiness"]))))

    def validate(self, db):
        records = db.execute(
            select(
                PolicyEmbedding.citation,
                PolicyEmbedding.content_hash,
                PolicyEmbedding.model_id,
                PolicyEmbedding.model_revision,
            )
        ).all()
        if {r.citation: r.content_hash for r in records} != self.expected or any(
            r.model_id != MODEL_ID or r.model_revision != MODEL_REVISION for r in records
        ):
            raise RetrievalUnavailable("Policy embeddings are missing, stale or incompatible")

    def check_ready(self):
        try:
            with Session(self.engine) as db:
                self.validate(db)
        except Exception:
            raise RetrievalUnavailable("PostgreSQL policy index is unavailable") from None

    def scores(self, query, mode):
        if mode not in {"vector", "hybrid"}:
            raise RetrievalUnavailable("Unsupported retrieval mode")
        with self.lock:
            started = time.perf_counter()
            vector = checked_vector(next(iter(self.encoder.embed([query]))))
            self.last_embedding_ms = (time.perf_counter() - started) * 1000
        try:
            with Session(self.engine) as db:
                self.validate(db)
                distance = PolicyEmbedding.embedding.cosine_distance(vector)
                semantic = dict(
                    db.execute(
                        select(PolicyEmbedding.citation, (1 - distance).label("similarity"))
                        .order_by(distance, PolicyEmbedding.citation)
                        .limit(CANDIDATE_LIMIT)
                    ).all()
                )
                keyword = {}
                if mode == "hybrid":
                    # Native PostgreSQL FTS: an independently ranked list, not BM25.
                    query_expression = func.websearch_to_tsquery("english", query)
                    document = func.to_tsvector("english", PolicyEmbedding.content)
                    ranking = func.ts_rank_cd(document, query_expression)
                    keyword = dict(
                        db.execute(
                            select(PolicyEmbedding.citation, ranking)
                            .where(document.bool_op("@@")(query_expression))
                            .order_by(ranking.desc(), PolicyEmbedding.citation)
                            .limit(CANDIDATE_LIMIT)
                        ).all()
                    )
        except RetrievalUnavailable:
            raise
        except Exception:
            raise RetrievalUnavailable("PostgreSQL retrieval is temporarily unavailable") from None
        return (
            tuple(float(semantic.get(c.citation, 0)) for c in self.chunks),
            tuple(float(keyword.get(c.citation, 0)) for c in self.chunks),
        )
