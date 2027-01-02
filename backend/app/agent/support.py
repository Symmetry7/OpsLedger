"""Deterministic routes for common support turns and their clarification slots."""

import re

from app.agent.models import AgentState
from app.agent.sessions import change_request, fenced
from app.agent.understanding import has_product_description, product_matches
from app.execution.retry import RetryExhausted, RetryPolicy, TransientFailure, retry
from app.execution.sessions import require_session
from app.models import Conversation, Order
from app.seed import CHAOS_LOOKUP_ORDER_ID
from app.tools.registry import ToolRegistry


def support_intent(message):
    text = message.casefold().strip(" .?!,।")
    if re.search(r"\b(tax|cryptocurrency|statutory|legal damages)\b", text):
        return None  # Let policy retrieval establish evidence or abstain.
    refund = re.search(r"\b(refund|money back|paisa|paise)\b|रिफंड|पैस", text)
    returns = re.search(r"\breturn\b|वापस", text)
    if re.search(
        r"\b(changed my mind|never mind|forget (?:it|that)|don.t (?:refund|return))\b", text
    ):
        return "withdraw"
    if re.search(r"\b(cancelled|canceled|cancel kyu|cancel kyun)\b|रद्द", text) and not refund:
        return "cancellation_status"
    if re.search(r"\b(why|less|deduct\w*|kam)\b|क्यों|कम", text) and (
        refund or "less" in text or "deduct" in text
    ):
        return "refund_explanation"
    if re.search(r"\b(how much|kitna|kitne)\b|कितन", text):
        return "refund_calculation"
    if refund and re.search(r"\b(when|timeline|kab|aayega|ayega)\b|कब", text):
        return "refund_timeline"
    if refund and (
        text in {"refund", "my refund", "mera refund", "मेरा रिफंड"}
        or re.search(r"\b(status|where|received|recorded|been refunded|what about)\b|स्थिति", text)
    ):
        return "refund_status"
    if re.search(
        r"\b(review the refund|review my refund|i want (?:my money back|a refund)|"
        r"refund (?:me|my order)|request a refund|please refund|"
        r"mujhe refund chahiye|refund kar do)\b|रिफंड चाहिए",
        text,
    ):
        return "refund_request"
    if re.search(r"\b(replacement|replace my|exchange)\b|बदल", text):
        return "replacement"
    if re.search(r"\b(complaint|complain|speak to support)\b|शिकायत", text):
        return "complaint"
    if (refund or returns) and re.search(
        r"\b(can i|am i|eligible|can you check|ka refund|kya main|kar sakt[ai])\b|क्या|सक[त]", text
    ):
        return "product_return" if returns else "refund_eligibility"
    if re.search(r"\b(where is|where.s)\b", text) or re.search(r"\b(kahan|kahaan)\b", text):
        return "order_tracking"
    if re.fullmatch(
        r"(?:(?:yes[, ]+)?unused|why|when|it|haan wahi|हाँ वही|what about (?:the )?other one|"
        r"when will i get it|aur kab|unused|used|unopened|not used)",
        text,
    ):
        return "follow_up"
    return None


def declared_condition(message):
    if re.search(r"\b(?:unused|unopened|not used|never used)\b|इस्तेमाल नहीं", message, re.I):
        return "unused"
    if re.search(r"\bused\b|इस्तेमाल किया", message, re.I):
        return "used"
    return None


def lookup_with_retry(bridge, order_id, account_id, route):
    runtime = bridge.runtime
    if order_id == CHAOS_LOOKUP_ORDER_ID and route in {"order_tracking", "product_lookup"}:
        with runtime.factory() as db:
            owner = require_session(db, bridge.session_id, runtime.now())
            order = db.get(Order, order_id)
            simulate = (
                owner.chaos_enabled
                and order
                and order.account_id == account_id
                and order.chaos_scenario == "lookup_503"
            )
        if simulate:
            first = True

            def read():
                nonlocal first
                if first:
                    first = False
                    raise TransientFailure()
                return bridge.call("lookup_order", {"order_id": order_id})

            def scheduled(attempt, code, delay, duration):
                bridge.trace(
                    "lookup.retrying",
                    {
                        "attempt": attempt,
                        "code": code,
                        "delay_ms": round(delay * 1000),
                    },
                )

            try:
                result = retry(
                    read,
                    RetryPolicy(base_delay=1.5, max_delay=1.5),
                    clock=runtime.monotonic,
                    sleeper=runtime.sleeper,
                    on_retry=scheduled,
                )
                bridge.trace("lookup.recovered", {"attempt": 2, "status": result.get("status")})
                return result
            except RetryExhausted:
                bridge.lookup_error = "lookup_unavailable"
                return {"status": "unavailable"}
    return bridge.call("lookup_order", {"order_id": order_id})


def handle_support(bridge, route, message, reference):
    runtime, conversation_id = bridge.runtime, bridge.conversation_id
    bridge.order_intent = route
    with runtime.factory() as db:
        conversation = db.get(Conversation, conversation_id)
        state = db.get(AgentState, conversation_id)
        account, active = conversation.account_id, conversation.order_id
        memory = state.pending or {}
        previous_request = state.request
        matches = () if reference.order_id else product_matches(db, account, message)
    if route == "follow_up":
        previous = memory.get("intent")
        if re.search(r"other one", message, re.I):
            with runtime.factory() as db:
                order = db.get(Order, active) if active else None
                matches = product_matches(db, account, order.product_name) if order else ()
            matches = tuple(match for match in matches if match[0] != active)
            active = None
            if not matches:
                bridge.clarification = "Which other order would you like me to check?"
                return
        if previous == "clarification":
            bridge.clarification = "Which order would you like me to check?"
            return
        if previous in {
            "refund_status",
            "refund_timeline",
            "product_return",
            "refund_request",
            "refund_calculation",
            "refund_eligibility",
        } and re.search(r"\b(when|kab)\b|कब", message, re.I):
            route = "refund_timeline"
        elif previous in {"refund_status", "refund_timeline"}:
            route = "refund_timeline" if "when" in message.casefold() else previous
        elif previous and (
            declared_condition(message) or message.casefold().strip(" .?!") != "why"
        ):
            route = previous
        elif previous in {
            "refund_request",
            "refund_calculation",
            "product_return",
            "refund_eligibility",
        }:
            route = "refund_explanation"
        elif previous == "cancellation_status":
            route = previous
        elif declared_condition(message):
            route = "refund_eligibility"
        elif active:
            route = "order_tracking"
        else:
            bridge.clarification = "What would you like me to check?"
            return
    elif route == "product_lookup" and memory.get("waiting") and reference.order_id:
        route = memory["intent"]
        bridge.language = memory.get("language", bridge.language)
    bridge.order_intent = route

    def remember(**values):
        with runtime.factory.begin() as db:
            state = fenced(db, conversation_id, bridge.token, runtime.now())
            state.pending = {"intent": route, "language": bridge.language, **values}

    if route == "complaint":
        bridge.support_reply = (
            "I can help check your order here. If you’d like to make a complaint, contact support "
            "with your order ID and what happened."
        )
        remember(intent="clarification")
        return
    if route == "replacement":
        bridge.call("search_policies", {"query": "warranty replacement"})
        remember(intent="clarification")
        return
    if route == "withdraw":
        bridge.support_reply = (
            "Okay, I'll stop here. You can ask about your order whenever you're ready."
        )
        remember(intent="clarification")
        return
    declared = declared_condition(message)
    condition = declared
    if reference.error:
        bridge.lookup_error = reference.error
        remember(intent="clarification")
        return
    if len(matches) > 1:
        bridge.clarification = (
            "Which order do you mean? "
            + ", ".join(f"{name} ({identifier})" for identifier, name in matches)
            + "."
        )
        remember(waiting=True, condition=condition)
        return

    order_id = reference.order_id or (matches[0][0] if matches else active)
    named_product = re.search(
        r"\b(?:meri|mera)\s+(?!order\b|refund\b|paisa\b)([a-z-]+)\s+ka\s+refund\b"
        r"|\breturn my\s+(?!order\b|item\b|purchase\b)([a-z-]+)",
        message,
        re.I,
    )
    if (
        (route == "order_tracking" or named_product)
        and not reference.order_id
        and not matches
        and (named_product or has_product_description(message))
    ):
        order_id = None
    if not order_id:
        bridge.lookup_error = "missing_order_id"
        remember(waiting=True, condition=condition or memory.get("condition"))
        return

    result = lookup_with_retry(bridge, order_id, account, route)
    if result.get("status") != "found":
        remember(intent="clarification")
        return
    condition = (
        condition
        or (
            memory.get("condition")
            if memory.get("order_id") == order_id
            or memory.get("waiting")
            and memory.get("order_id") is None
            else None
        )
        or (
            previous_request.get("merchandise_condition")
            if previous_request.get("order_id") == order_id
            else None
        )
        or "unknown"
    )
    if declared is not None and previous_request.get("order_id") == order_id:
        with runtime.factory.begin() as db:
            state = fenced(db, conversation_id, bridge.token, runtime.now())
            if state.request.get("reason") == "return":
                change_request(
                    db, state, {**state.request, "merchandise_condition": declared}, runtime.now()
                )
    remember(order_id=order_id, condition=condition)
    if route in {
        "order_tracking",
        "product_lookup",
        "cancellation_status",
        "refund_status",
        "refund_timeline",
    }:
        bridge.status_question = True
        return

    arguments = {"order_id": order_id, "reason": "return", "merchandise_condition": condition}
    if route == "refund_request" and not bridge.order_facts.refunds:
        bridge.call("check_refund_eligibility", arguments)
        if bridge.decision and "customer_reported_merchandise_condition" in (
            bridge.decision.get("missing_evidence") or []
        ):
            remember(order_id=order_id, condition=condition, waiting=True)
        if not bridge.decision and not bridge.proposal:
            bridge.support_reply = (
                "There's already a refund request to review for this order. "
                "Check its status before trying again."
            )
        return
    with runtime.factory() as db:
        result = ToolRegistry(db, runtime.kb, clock=lambda: runtime.now().date()).execute(
            "check_refund_eligibility", arguments
        )
    bridge.decision = {
        "status": result.status,
        "summary": result.summary,
        "financial": result.financial.model_dump(mode="json") if result.financial else None,
        "policy_citations": [c.citation for c in result.citations],
        "reason_codes": list(result.reason_codes),
        "missing_evidence": list(result.missing_evidence),
    }
    # A current proposal owns its operation; explain it using its existing validated path.
    if "EXISTING_OPERATION" in result.reason_codes and route in {
        "refund_explanation",
        "refund_calculation",
    }:
        bridge.call("explain_refund", {})
    if "customer_reported_merchandise_condition" in (bridge.decision.get("missing_evidence") or []):
        remember(order_id=order_id, condition=condition, waiting=True)
