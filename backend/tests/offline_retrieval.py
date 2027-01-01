"""Explicit historical ranking double for offline business/safety tests only.

Not installed in the application. These tests prove precedence, grounding and
workflows, not PostgreSQL/vector ranking quality. Genuine retrieval is tested
separately against isolated PostgreSQL with the real pinned ONNX model.
"""

from tests.historical_bm25 import BM25Index, tokenize


class OfflineRetrieval:
    source = "offline_test_double"

    def __init__(self, chunks):
        self.index = BM25Index(tuple(f"{c.section_title}\n{c.section_text}" for c in chunks))

    def scores(self, query, mode):
        keyword = self.index.scores(tokenize(query))
        return (tuple(0.0 for _ in keyword), keyword)
