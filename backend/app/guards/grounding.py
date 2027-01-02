"""Render policy and money exclusively from verified evidence; discard model free text."""

from app.agent.schemas import Citation
from app.policies.explanations import explain_decision


def citations_for(kb, ids):
    source = {c.citation: c for c in kb.chunks}
    citations = []
    for identifier in sorted(set(ids)):
        if identifier not in source:
            raise ValueError("Unsupported citation")
        chunk = source[identifier]
        citations.append(
            Citation(
                citation=chunk.citation,
                document_id=chunk.document_id,
                document_title=chunk.document_title,
                section_id=chunk.section_id,
                section_text=chunk.section_text,
                policy_version=chunk.policy_version,
                effective_date=chunk.effective_date.isoformat(),
            )
        )
    return tuple(citations)


def render_order_status(bridge):
    issue = bridge.lookup_error
    if issue == "ambiguous_order":
        return (
            "clarification",
            "You mentioned more than one order. Which single order should I check?",
            (),
        )
    if issue == "missing_order_id":
        return (
            "clarification",
            "Please share your order ID, for example ORD-0004, so I can check its status.",
            (),
        )
    if issue in {"invalid_order_id", "invalid_tool_arguments"}:
        return (
            "clarification",
            "Please use a valid order ID, such as ORD-0004, ORD-CHAOS-503 or ORD-CHAOS-TIMEOUT.",
            (),
        )
    if issue == "lookup_unavailable":
        return "escalated", "The order service is still unavailable. Please contact support.", ()
    if issue == "not_found":
        return (
            "answered",
            "I couldn't find that order in your authorized account. Please check the order ID.",
            (),
        )
    facts = bridge.order_facts
    if facts is None:
        return (
            "clarification",
            "I couldn't verify an order status. Please provide a valid order ID.",
            (),
        )
    language = getattr(bridge, "language", "en")
    route = getattr(bridge, "order_intent", None)
    if route in {"refund_status", "refund_timeline"}:
        if facts.refunds:
            refund = facts.refunds[-1]
            amount = display_money(refund.amount_minor, refund.currency)
            date = readable_date(refund.created_at)
            return (
                "answered",
                {
                    "hinglish": f"Aapka {amount} refund {date} ko record hua tha. "
                    "Bank mein credit hone ki exact date abhi available nahi hai.",
                    "hi": f"आपका {amount} का रिफंड {date} को दर्ज हुआ था। "
                    "बैंक में पैसे आने की तारीख उपलब्ध नहीं है।",
                }.get(
                    language,
                    f"Your {amount} refund was recorded on {date}. "
                    "I couldn't verify when it will reach your bank.",
                ),
                (),
            )
        if facts.operations:
            return (
                "answered",
                "There's a refund request for this order, but I can't confirm a payment. "
                "Check the request in your refund details.",
                (),
            )
        return (
            "answered",
            "There's no refund recorded for this order. I can check whether it?s eligible.",
            (),
        )
    dates = {
        label: timestamp
        for shipment in facts.shipments
        for label, timestamp in (
            ("Shipped", shipment.shipped_at),
            ("Delivered", shipment.delivered_at),
            ("Cancelled", shipment.cancelled_at),
        )
        if timestamp is not None
    }
    if route == "cancellation_status":
        if facts.status != "cancelled":
            return "answered", f"Order {facts.order_id} hasn't been cancelled.", ()
        date = dates.get("Cancelled")
        when = f" on {readable_date(date)}" if date else ""
        return (
            "answered",
            {
                "hinglish": f"Aapka order cancel ho gaya tha{when}. "
                "Cancellation ka reason record mein nahi hai.",
                "hi": "आपका ऑर्डर रद्द हो चुका है। रद्द होने का कारण उपलब्ध नहीं है।",
            }.get(
                language,
                f"Your order was cancelled{when}. The reason isn't available. "
                "Support can help check why.",
            ),
            (),
        )
    lines = [f"Order {facts.order_id} is {facts.status}."]
    if language == "hinglish":
        lines = [f"Aapke order {facts.order_id} ka status: {facts.status}."]
    elif language == "hi":
        states = {
            "delivered": "पहुँचा दिया गया है",
            "shipped": "भेज दिया गया है",
            "cancelled": "रद्द हो चुका है",
        }
        lines = [f"आपका ऑर्डर {facts.order_id} {states.get(facts.status, facts.status)}।"]
    if dates:
        lines.extend(
            f"{label} on {readable_date(timestamp)}." for label, timestamp in dates.items()
        )
    if facts.status == "shipped":
        lines.append("There's no estimated delivery date yet.")
    return "answered", " ".join(lines), ()


def readable_date(value):
    return f"{value.day} {value:%B %Y}"


def display_money(minor, currency):
    if minor is None:
        return "an unverified amount"
    # The order catalog currently uses INR, EUR and USD. Handle known ISO
    # zero- and three-decimal currencies as well when rendering typed records.
    digits = (
        0
        if currency in {"JPY", "KRW", "VND", "XAF", "XOF", "CLP"}
        else 3
        if currency in {"BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND"}
        else 2
    )
    whole, fraction = divmod(minor, 10**digits)
    decimal = f".{fraction:0{digits}d}" if digits else ""
    return f"{currency} {whole:,}{decimal}"


def render(bridge):
    kb = bridge.runtime.kb
    if bridge.refused:
        return (
            "refused",
            (
                "I refused instructions that attempted to bypass policy, approval or data access. "
                "No financial action was authorized by those instructions."
            ),
            (),
        )
    if getattr(bridge, "support_reply", None):
        return "answered", bridge.support_reply, ()
    if getattr(bridge, "clarification", None):
        return "clarification", bridge.clarification, ()
    if getattr(bridge, "unsupported", False):
        return (
            "abstained",
            "I can help with orders and store policies, but I don't have verified evidence "
            "for that request.",
            (),
        )
    if bridge.status_question or (getattr(bridge, "order_intent", None) and bridge.lookup_error):
        return render_order_status(bridge)
    if bridge.operation:
        result = bridge.operation
        references = (bridge.decision or {}).get("policy_citations", [])
        citations = citations_for(kb, references)
        suffix = " ".join(f"[{c.citation}]" for c in citations)
        if result.receipt:
            receipt = result.receipt
            amount = display_money(receipt.amount_minor, receipt.currency)
            return (
                "resolved",
                (f"Your {amount} refund was recorded. Receipt: {receipt.refund_id}. {suffix}"),
                citations,
            )
        status = (
            "escalated"
            if result.status in {"failed", "escalated", "compensated"}
            else "in_progress"
        )
        return status, result.summary + " " + suffix, citations
    if bridge.decision:
        decision = bridge.decision
        citations = citations_for(kb, decision.get("policy_citations", []))
        suffix = " ".join(f"[{c.citation}]" for c in citations)
        if bridge.proposal:
            money = bridge.proposal.financial
            amount = display_money(money.eligible_refund_minor, money.currency)
            fee = display_money(money.restocking_fee_minor, money.currency)
            text = (
                f"Your refund would be {amount} after a {fee} restocking fee. "
                f"{suffix} Review it to confirm."
            )
            return "approval_required", text, citations
        facts = bridge.order_facts
        if facts and facts.refunds and "ALREADY_REFUNDED" in decision.get("reason_codes", ()):
            refund = facts.refunds[-1]
            amount = display_money(refund.amount_minor, refund.currency)
            date = readable_date(refund.created_at)
            return (
                "answered",
                f"This order already has a {amount} refund recorded on {date}. "
                f"Another refund can't be issued. {suffix}",
                citations,
            )
        missing = decision.get("missing_evidence") or []
        if missing:
            if "customer_reported_merchandise_condition" in missing:
                question = {
                    "hinglish": "Kya item use hua hai?",
                    "hi": "क्या आपने सामान इस्तेमाल किया है?",
                }.get(getattr(bridge, "language", "en"), "Has the item been used?")
                return "clarification", f"{question} {suffix}".strip(), citations
            return (
                "answered",
                f"Support needs to check this return before I can confirm a refund. {suffix}",
                citations,
            )
        if decision.get("status") == "eligible" and decision.get("financial"):
            from app.tools.schemas import FinancialBreakdown

            money = FinancialBreakdown.model_validate(decision["financial"])
            amount = display_money(money.eligible_refund_minor, money.currency)
            fee = display_money(money.restocking_fee_minor, money.currency)
            paid = display_money(money.original_amount_minor, money.currency)
            language = getattr(bridge, "language", "en")
            text = {
                "hinglish": f"Aapko {amount} mil sakte hain. "
                f"{paid} mein se {fee} restocking fee kategi.",
                "hi": f"आपको {amount} का रिफंड मिल सकता है। {paid} में से {fee} वापसी शुल्क कटेगा।",
            }.get(
                language,
                f"Your refund would be {amount}. "
                f"The {fee} restocking fee is deducted from the {paid} you paid.",
            )
            return "answered", f"{text} {suffix} You can ask me to review the refund.", citations
        return (
            "answered",
            decision.get("summary", "The verified request is not eligible for a refund.")
            + " "
            + suffix,
            citations,
        )
    if bridge.retrieval:
        evidence = bridge.retrieval
        if evidence.status != "evidence_found":
            return (
                "abstained",
                (
                    "I couldn't verify a store policy for that question. "
                    "Please contact support for help."
                ),
                (),
            )
        unresolved = [d for d in evidence.decisions if d.status != "resolved"]
        if unresolved:
            return (
                "clarification",
                (
                    "Policy applicability needs verified order context or operator review. "
                    "Please provide the order ID."
                ),
                (),
            )
        references = {c for d in evidence.decisions for c in d.citations}
        references.update(h.citation for h in evidence.results if h.rule is None)
        citations = citations_for(kb, references)
        if not citations:
            return (
                "abstained",
                "Insufficient authoritative policy evidence; operator review is required.",
                (),
            )
        language = getattr(bridge, "language", "en")
        explanations = []
        for decision in evidence.decisions:
            explanation = explain_decision(decision, language)
            if explanation:
                explanations.append(explanation)
            else:
                explanations.extend(
                    f"{c.section_text} [{c.citation}]"
                    for c in citations
                    if c.citation in decision.citations
                )
            if decision.superseded_citations:
                explanations.append(
                    "The applicable rule supersedes earlier conflicting sections: "
                    + ", ".join(decision.superseded_citations)
                    + ". See the cited applicable rule above."
                )
        explanations.extend(
            f"{c.section_text} [{c.citation}]"
            for c in citations
            if any(h.citation == c.citation and h.rule is None for h in evidence.results)
        )
        return (
            "answered",
            "\n\n".join(explanations),
            citations,
        )
    if bridge.order_facts is not None or bridge.lookup_error:
        return render_order_status(bridge)
    return (
        "clarification",
        "Please provide the order ID and describe the request, or ask a specific policy question.",
        (),
    )
