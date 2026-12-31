"""Render policy and money exclusively from verified evidence; discard model free text."""

from app.agent.schemas import Citation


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
        # Exact source excerpts are deliberately rendered rather than unchecked paraphrases.
        return (
            "answered",
            "\n\n".join(f"{c.section_text} [{c.citation}]" for c in citations),
            citations,
        )
    if bridge.order_facts is not None or bridge.lookup_error:
        return render_order_status(bridge)
    return (
        "clarification",
        "Please provide the order ID and describe the request, or ask a specific policy question.",
        (),
    )
