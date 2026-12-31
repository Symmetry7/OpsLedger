"""Conservative routing hints; never a source of facts or financial authority."""

import re

from app.guards.injection import ORDER_IDS


def is_order_status(message):
    if re.search(
        r"\b(refund|return|policy|policies|fee|warranty|cancel|approve|approval|tax|legal)\b",
        message,
        re.I,
    ):
        return False
    return bool(
        re.search(
            r"\b(status|track(?:ing)?|shipment|shipping|delivery|delivered|shipped|dispatch|arriv\w*)\b"
            r"|\bwhere\b.{0,40}\border\b|\border\b.{0,30}\b(kahan|kahaan|kab)\b"
            r"|\b(kab|kahan|kahaan)\b.{0,30}\border\b",
            message,
            re.I,
        )
    )


def status_order_id(message, remembered):
    candidates = re.findall(r"\bORD(?=-|\d|\b)[^\s,?.!;:]*", message, re.I)
    if candidates:
        if len(candidates) != 1 or not ORDER_IDS.fullmatch(candidates[0]):
            return None, "invalid_order_id"
        return candidates[0].upper(), None
    if re.search(r"\border(?:\s+id)?\s*[:#]?\s*[#]?[\w-]*\d[\w-]*", message, re.I):
        return None, "invalid_order_id"
    return (remembered, None) if remembered else (None, "missing_order_id")
