import numpy as np
import pytest

from app.policies.embedding import EmbeddingIndex, RetrievalUnavailable, reciprocal_rank_fusion
from app.policies.service import PolicyKnowledgeBase
from app.policies.types import PolicyContext, SearchRequest


class Encoder:
    def __init__(self):
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        for text in texts:
            # Explicit synthetic vectors for cache/normalization tests, not semantic quality.
            yield np.array([len(text) + 1, sum(map(ord, text)) % 23 + 1, 3], dtype=np.float32)


def test_embeddings_are_normalized_cached_and_keep_stable_citation_identity(tmp_path):
    kb, encoder = PolicyKnowledgeBase(), Encoder()
    first = EmbeddingIndex(kb.chunks, tmp_path, tmp_path, encoder=encoder)
    assert first.vectors.shape == (33, 3)
    assert np.allclose(np.linalg.norm(first.vectors, axis=1), 1)
    assert first.metadata["citations"] == [c.citation for c in kb.chunks]
    second = EmbeddingIndex(kb.chunks, tmp_path, tmp_path, encoder=encoder)
    assert second.cache_hit and encoder.calls == 1
    assert first.scores("refund fee") == second.scores("refund fee")


def test_policy_changes_invalidate_embedding_index(tmp_path):
    kb, encoder = PolicyKnowledgeBase(), Encoder()
    first = EmbeddingIndex(kb.chunks, tmp_path, tmp_path, encoder=encoder)
    chunks = (
        kb.chunks[0].model_copy(
            update={"section_text": "Changed policy text for cache invalidation"}
        ),
        *kb.chunks[1:],
    )
    second = EmbeddingIndex(chunks, tmp_path, tmp_path, encoder=encoder)
    assert first.kb_hash != second.kb_hash and not second.cache_hit
    assert encoder.calls == 2


def test_invalid_cache_is_rebuilt_without_pickle(tmp_path):
    kb, encoder = PolicyKnowledgeBase(), Encoder()
    first = EmbeddingIndex(kb.chunks, tmp_path, tmp_path, encoder=encoder)
    next(tmp_path.glob("*.npz")).write_bytes(b"corrupt")
    second = EmbeddingIndex(kb.chunks, tmp_path, tmp_path, encoder=encoder)
    assert not second.cache_hit and np.array_equal(first.vectors, second.vectors)


def test_rrf_has_explicit_deterministic_ties():
    result = reciprocal_rank_fusion([2, 1, 0], [1, 2, 0], ["A", "B", "C"])
    assert result[0] == result[1] == 1 / 61 + 1 / 62
    assert result[2] == 0


@pytest.mark.parametrize("mode", ["vector", "hybrid"])
def test_semantic_mode_never_silently_falls_back_without_local_index(mode):
    kb = PolicyKnowledgeBase()
    kb.retrieval = None
    with pytest.raises(RetrievalUnavailable):
        kb.search(SearchRequest(query="restocking fee", mode=mode))


@pytest.mark.parametrize("mode", ["vector", "hybrid"])
def test_unsupported_queries_abstain_in_all_modes(tmp_path, mode):
    kb = PolicyKnowledgeBase()
    response = kb.search(SearchRequest(query="tax cryptocurrency", mode=mode))
    assert response.status == "insufficient_evidence" and not response.results


@pytest.mark.parametrize("mode", ["vector", "hybrid"])
def test_precedence_and_supersession_remain_independent_of_vector_ranking(tmp_path, mode):
    kb = PolicyKnowledgeBase()
    index = EmbeddingIndex(kb.chunks, tmp_path, tmp_path, encoder=Encoder())

    class SyntheticSemantic:
        def scores(self, query, mode):
            values = index.scores(query)
            return values, tuple(0.0 for _ in values)

    kb.retrieval = SyntheticSemantic()
    response = kb.search(
        SearchRequest(
            query="restocking fee",
            top_k=20,
            mode=mode,
            context=PolicyContext(
                as_of="2026-12-30",
                purchased_on="2026-12-15",
                region="US",
                tier="standard",
                status="delivered",
                defective=False,
                order_id="ORD-0004",
                chaos_mode=False,
            ),
        )
    )
    assert all(hit.citation != "POL-REFUND@1.0#RET-02" for hit in response.results)
    winner = kb.resolver.resolve(
        "restocking_fee_bps",
        PolicyContext(
            as_of="2026-12-30",
            purchased_on="2026-12-15",
            region="US",
            tier="standard",
            defective=False,
            status="delivered",
        ),
    )
    assert winner.value == 500 and winner.citations == ("POL-ADDENDUM@1.0#ADD-01",)
