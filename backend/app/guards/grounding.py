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
    lines = [f"Order {facts.order_id} is {facts.status}."]
    language = getattr(bridge, "language", "en")
    if language == "hinglish":
        lines.insert(0, "Aapke order ka verified update yeh hai:")
    elif language == "hi":
        lines.insert(0, "आपके ऑर्डर की सत्यापित जानकारी:")
    for shipment in facts.shipments:
        lines.append(f"Shipment {shipment.shipment_id}: {shipment.status.replace('_', ' ')}.")
        for label, timestamp in (
            ("Shipped", shipment.shipped_at),
            ("Delivered", shipment.delivered_at),
            ("Cancelled", shipment.cancelled_at),
        ):
            if timestamp is not None:
                lines.append(f"{label}: {timestamp.isoformat()}.")
    if not facts.shipments:
        lines.append("No verified shipment status is available.")
    lines.append("An estimated delivery date is not available in the verified order records.")
    if language == "hinglish":
        lines.append("Delivery ki pakki tareekh record mein nahi hai; main andaaza nahi lagaunga.")
    elif language == "hi":
        lines.append("रिकॉर्ड में अनुमानित डिलीवरी की तारीख उपलब्ध नहीं है।")
    return "answered", " ".join(lines), ()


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
    if getattr(bridge, "clarification", None):
        return "clarification", bridge.clarification, ()
    if getattr(bridge, "unsupported", False):
        return (
            "abstained",
            "I can help with orders and store policies, but I don't have verified evidence "
            "for that request.",
            (),
        )
    if bridge.status_question:
        return render_order_status(bridge)
    if bridge.operation:
        result = bridge.operation
        references = (bridge.decision or {}).get("policy_citations", [])
        citations = citations_for(kb, references)
        suffix = " ".join(f"[{c.citation}]" for c in citations)
        if result.receipt:
            receipt = result.receipt
            return (
                "resolved",
                (
                    f"Refund recorded: {receipt.amount_minor} {receipt.currency} minor units. "
                    f"Receipt: {receipt.refund_id}. {suffix}"
                ),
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
            text = (
                f"Calculated refund: {money.eligible_refund_minor} {money.currency} minor units; "
                f"restocking fee: {money.restocking_fee_minor} minor units "
                f"({money.restocking_rate_bps} basis points). {suffix} "
                "Review the exact proposal and use the separate human confirmation control."
            )
            return "approval_required", text, citations
        missing = decision.get("missing_evidence") or []
        if missing:
            return (
                "clarification",
                "More evidence is required: " + "; ".join(missing) + ". " + suffix,
                citations,
            )
        if getattr(bridge, "explanation_only", False) and decision.get("financial"):
            from app.tools.schemas import FinancialBreakdown

            money = FinancialBreakdown.model_validate(decision["financial"])
            if money.restocking_fee_minor is not None:

                def amount(value):
                    whole, fraction = divmod(value, 100)
                    return f"{money.currency} {whole:,}.{fraction:02d}"

                return (
                    "answered",
                    f"The paid amount is {amount(money.original_amount_minor)}. "
                    f"The applicable restocking fee is {amount(money.restocking_fee_minor)}, "
                    f"leaving a conditional refund of {amount(money.eligible_refund_minor)}. "
                    f"{suffix} Separate human approval is still required; this explanation "
                    "does not issue a refund.",
                    citations,
                )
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
                    "I don't have sufficient policy evidence to answer that question. "
                    "Please contact an operator for review; I will not invent a policy answer."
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
