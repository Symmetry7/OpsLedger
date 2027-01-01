"""Bounded interpretation hints. SQL ownership and typed tools remain authoritative."""

import re
from difflib import SequenceMatcher
from typing import Literal

from pydantic import Field, StrictStr
from sqlalchemy import select

from app.agent.intents import is_order_status
from app.models import Order
from app.order_ids import parse_order_reference
from app.tools.schemas import ToolModel

Intent = Literal[
    "greeting",
    "order_tracking",
    "product_lookup",
    "policy_question",
    "refund_eligibility",
    "refund_execution",
    "clarification",
    "unsupported",
]


class ClassifiedRequest(ToolModel):
    intent: Intent
    language: Literal["en", "hi", "hinglish"] = "en"
    product_query: StrictStr = Field(default="", max_length=160)
    policy_query: StrictStr = Field(default="", max_length=300)


def language_of(message):
    if re.search(r"[\u0900-\u097f]", message):
        return "hi"
    if re.search(
        r"\b(mera|meri|kab|aayega|hai|hain|kyun|kyu|karo|bhai|kaise|mujhe)\b", message, re.I
    ):
        return "hinglish"
    return "en"


def deterministic_intent(message):
    text = message.casefold()
    # Money/policy terms precede tracking: 'refund status' must not become shipment status.
    if re.search(
        r"\b(refund|return|fee|restocking|replacement|warranty|policy|policies|cancel)\b|वापस|रिफंड|पैसे",
        text,
    ):
        if re.search(
            r"\b(why|less|kam|kyun|kyu|fee|policy|policies|window|replacement|warranty)\b|क्यों|कम",
            text,
        ):
            return "policy_question"
        return None  # Existing bounded agent handles substantive eligibility/action intent.
    if is_order_status(message) or re.search(
        r"\b(kab|aayega|pahuncha|package|parcel)\b|कब|पहुंच|ऑर्डर", text
    ):
        return "order_tracking"
    reference = parse_order_reference(message)
    if reference.order_id and re.fullmatch(
        r"\s*(?:(?:give me|what about|check|show|look up|lookup|please look up|hi|hello)\s+)?"
        r"ORD-(?:[0-9]{4}|CHAOS-503|CHAOS-TIMEOUT)[.!?\s]*",
        reference.normalized_message.strip(" \t\n()[]{}\"'“”‘’।«»"),
        re.I,
    ):
        return "product_lookup"
    return None


def product_matches(db, account_id, query):
    """Token similarity against ONLY authorized product names/SKUs; return ties, never guess.

    A distinctive exact word or a conservative multi-word similarity can match. Repeated
    orders for the best product remain separate choices. No customer notes are read.
    """
    words = re.findall(r"[a-z0-9]+", query.casefold())[:80]
    if not words:
        return ()
    rows = db.execute(
        select(Order.id, Order.product_name, Order.sku)
        .where(Order.account_id == account_id)
        .order_by(Order.id)
        .limit(101)
    ).all()
    # Refuse a truncated account catalog rather than claim uniqueness.
    if len(rows) > 100:
        return ()
    ranked = []
    for identifier, name, sku in rows:
        tokens = re.findall(r"[a-z0-9]+", name.casefold())
        scores = [max(SequenceMatcher(None, token, w).ratio() for w in words) for token in tokens]
        matched = [
            score
            for token, score in zip(tokens, scores, strict=True)
            if len(token) >= 4 and score >= 0.8
        ]
        exact_sku = bool(re.search(r"(?<![\w-])" + re.escape(sku) + r"(?![\w-])", query, re.I))
        exact_name_word = any(len(token) >= 5 and token in words for token in tokens)
        fuzzy_name = matched and sum(s >= 0.8 for s in scores) >= (len(tokens) + 1) // 2
        if exact_sku or exact_name_word or fuzzy_name:
            score = 2.0 if exact_sku else sum(scores) / len(scores)
            ranked.append((score, identifier, name))
    if not ranked:
        return ()
    best = max(r[0] for r in ranked)
    return tuple((identifier, name) for score, identifier, name in ranked if score >= best - 0.08)


def has_product_description(message):
    # Conservative: unknown nouns require clarification instead of silently reusing
    # an unrelated remembered order. This list is language glue, never a product catalog.
    glue = set(
        (
            "a an the my me i it its this that please can could would you give show check "
            "where when what how is are was has have been will get be do does did order "
            "orders id status track tracking shipment shipping delivery delivered shipped "
            "dispatch arrive arrived arriving package parcel about of for on in to with "
            "hi hello hey mera meri mere kab kahan kahaan aayega pahuncha hai hain kya ka ki"
        ).split()
    )
    return any(word not in glue for word in re.findall(r"[a-z]+", message.casefold()))
