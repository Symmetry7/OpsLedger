"""Offline lifecycle checks use explicitly synthetic vectors, not semantic-quality evidence."""

import numpy as np
import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.policies.embedding import RetrievalUnavailable
from app.policies.models import PolicyEmbedding
from app.policies.postgres import checked_vector, synchronize
from app.policies.service import PolicyKnowledgeBase


class SyntheticEncoder:
    def __init__(self):
        self.count = 0

    def embed(self, texts):
        for _ in texts:
            self.count += 1
            yield np.ones(384, dtype=np.float32)


def test_additive_index_is_idempotent_incremental_and_removes_only_derived_sections(
    engine, session
):
    kb, encoder = PolicyKnowledgeBase(), SyntheticEncoder()
    assert synchronize(engine, kb.chunks, encoder)["indexed"] == 33
    assert synchronize(engine, kb.chunks, encoder)["indexed"] == 0
    assert encoder.count == 33
    changed = (
        kb.chunks[0].model_copy(update={"section_text": "Test-only changed content"}),
        *kb.chunks[1:],
    )
    assert synchronize(engine, changed, encoder)["indexed"] == 1
    assert synchronize(engine, changed[:-1], encoder)["removed"] == 1
    with Session(engine) as db:
        assert len(list(db.scalars(select(PolicyEmbedding)))) == 32
        from app.models import Order, Refund

        assert len(list(db.scalars(select(Order)))) == 40
        assert len(list(db.scalars(select(Refund)))) == 8


def test_model_revision_change_reindexes_and_empty_corpus_refused(engine):
    kb, encoder = PolicyKnowledgeBase(), SyntheticEncoder()
    synchronize(engine, kb.chunks, encoder)
    with Session(engine) as db, db.begin():
        db.get(PolicyEmbedding, kb.chunks[0].citation).model_revision = "stale"
    assert synchronize(engine, kb.chunks, encoder)["indexed"] == 1
    with pytest.raises(ValueError):
        synchronize(engine, (), encoder)


@pytest.mark.parametrize(
    "vector", [[1, 2, 3], [0] * 384, [float("nan")] * 384, [float("inf")] * 384]
)
def test_invalid_or_incompatible_vectors_rejected(vector):
    with pytest.raises(RetrievalUnavailable):
        checked_vector(vector)
