"""Small in-memory Okapi BM25 index; floats here are relevance scores, never money."""

import math
import re
import unicodedata
from collections import Counter

STOPWORDS = frozenset(
    "a an and are as at be by can could customer do does for from had has have how i if in is it "
    "me my of on or order our please policy should that the their this to was we what when where "
    "which who will with would you your apply applies after before about tell explain many much "
    "day days item product get need want long take takes may receive policies".split()
)
ALIASES = {
    "refunds": "refund",
    "refunded": "refund",
    "returns": "return",
    "returning": "return",
    "fees": "fee",
    "defective": "defect",
    "damaged": "defect",
    "faulty": "defect",
    "broken": "defect",
    "shipping": "ship",
    "shipped": "ship",
    "shipment": "ship",
    "shipments": "ship",
    "delivery": "ship",
    "cancellation": "cancel",
    "cancelled": "cancel",
    "canceled": "cancel",
    "cancelling": "cancel",
    "processing": "process",
    "warranties": "warranty",
    "germany": "de",
    "india": "in",
    "usa": "us",
}


def tokenize(text: str) -> tuple[str, ...]:
    words = re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).casefold())
    return tuple(
        ALIASES.get(word, word) for word in words if word not in STOPWORDS and not word.isdecimal()
    )


class BM25Index:
    def __init__(self, texts: tuple[str, ...], k1: float = 1.2, b: float = 0.75):
        if not texts or not math.isfinite(k1) or k1 <= 0 or not 0 <= b <= 1:
            raise ValueError("BM25 requires documents, positive finite k1 and b in [0,1]")
        self.k1, self.b = k1, b
        self.frequencies = tuple(Counter(tokenize(text)) for text in texts)
        self.lengths = tuple(sum(counts.values()) for counts in self.frequencies)
        self.average_length = sum(self.lengths) / len(texts) or 1
        document_frequencies = Counter(term for counts in self.frequencies for term in counts)
        self.idf = {
            term: math.log(1 + (len(texts) - frequency + 0.5) / (frequency + 0.5))
            for term, frequency in document_frequencies.items()
        }

    def scores(self, terms: tuple[str, ...]) -> tuple[float, ...]:
        query_terms = sorted(set(terms))
        result = []
        for counts, length in zip(self.frequencies, self.lengths, strict=True):
            normalization = self.k1 * (1 - self.b + self.b * length / self.average_length)
            result.append(
                sum(
                    self.idf[term] * counts[term] * (self.k1 + 1) / (counts[term] + normalization)
                    for term in query_terms
                    if counts[term]
                )
            )
        return tuple(result)
