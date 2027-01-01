import re
import unicodedata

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
