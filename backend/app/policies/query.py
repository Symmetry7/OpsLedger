"""Transparent retrieval hints for the English corpus, never policy authority."""

import re

PHRASES = {
    "mera refund kam kyun hai": "restocking fee",
    "mera refund kam kyu hai": "restocking fee",
    "return kitne din mein kar sakta hoon": "return window",
    "refund kab milega": "refund processing business days",
    "रिफंड कम क्यों है": "restocking fee",
    "वापसी की अवधि क्या है": "return window",
}
SPELLINGS = {"restokcing": "restocking", "refnd": "refund", "retun": "return", "windo": "window"}


def retrieval_query(query):
    normalized = re.sub(r"\s+", " ", query.casefold()).strip(" .!?।")
    if normalized in PHRASES:
        return PHRASES[normalized]
    # Only exact supported phrases translate. Unknown/mixed domains stay present.
    return re.sub(r"\b[a-z]+\b", lambda m: SPELLINGS.get(m[0], m[0]), query)
