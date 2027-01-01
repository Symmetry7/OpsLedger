"""User-input normalization only. A recognized identifier is never ownership evidence.

The same contract is exercised against frontend/src/orderIds.ts using shared cases.
Tools accept only canonical identifiers; malformed or multiple IDs never pick an order.
"""

import re
import unicodedata
from dataclasses import dataclass

CANONICAL_ORDER_ID = r"ORD-(?:[0-9]{4}|CHAOS-503|CHAOS-TIMEOUT)"
CANONICAL = re.compile(CANONICAL_ORDER_ID)
_CANDIDATE = re.compile(
    r"(?<![\w-])ORD(?=[\d\s-]|$)[ \t]*(?:-[ \t]*)?[^\s,?!;:()\[\]{}“”‘’।«»\"']*", re.I
)
_NORMAL = re.compile(r"ORD[ \t]*(?:-[ \t]*)?([0-9]{4})", re.I)
_CHAOS = re.compile(r"ORD-CHAOS-(503|TIMEOUT)", re.I)


@dataclass(frozen=True)
class OrderReference:
    order_id: str | None
    error: str | None
    normalized_message: str


def parse_order_reference(message: str) -> OrderReference:
    identifiers = set()
    invalid = False

    def replace(match):
        nonlocal invalid
        if match.start() and unicodedata.category(message[match.start() - 1]).startswith("M"):
            return match[0]
        # Sentence punctuation is not part of an identifier; suffix punctuation is.
        token = match[0].rstrip(".")
        normal, chaos = _NORMAL.fullmatch(token), _CHAOS.fullmatch(token)
        canonical = "ORD-" + normal[1] if normal else token.upper() if chaos else None
        if canonical is None:
            invalid = True
            return match[0]
        identifiers.add(canonical)
        return canonical + match[0][len(token) :]

    normalized = _CANDIDATE.sub(replace, message)
    if invalid:
        return OrderReference(None, "invalid_order_id", message)
    if len(identifiers) > 1:
        return OrderReference(None, "ambiguous_order", message)
    return OrderReference(next(iter(identifiers), None), None, normalized)
