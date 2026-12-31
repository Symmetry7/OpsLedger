"""Pure proposal evaluation over database facts and the existing policy resolver."""

from datetime import UTC, date

from app.policies.service import PolicyKnowledgeBase
from app.policies.types import PolicyContext, PolicyDecision, RuleKey
from app.tools.schemas import (
    EligibilityInput,
    EligibilityResult,
    FinancialBreakdown,
    OrderFacts,
    ReasonCode,
)


class PolicyUnavailable(Exception):
    """Missing, conflicting or unsupported policy authority must fail closed."""


def evaluate_eligibility(
    request: EligibilityInput,
    facts: OrderFacts | None,
    kb: PolicyKnowledgeBase,
    *,
    today: date,
) -> EligibilityResult:
    requested_on = request.requested_on or today
    decisions: list[PolicyDecision] = []
    sources = {}
    missing: tuple[str, ...] = ()
    financial = (
        FinancialBreakdown(original_amount_minor=facts.total_minor, currency=facts.currency)
        if facts
        else None
    )

    def result(status, code: ReasonCode, summary, action, *, conditions=()):
        return EligibilityResult(
            order_id=request.order_id,
            requested_on=requested_on,
            status=status,
            reason_codes=(code,),
            summary=summary,
            facts_used=facts,
            applied_rules=tuple(decisions),
            citations=tuple(sources[k] for k in sorted(sources)),
            financial=financial,
            missing_evidence=missing,
            next_action=action,
            conditions=conditions,
        )

    def cite(document_id: str, section_id: str):
        # Bind prose requirements to real corpus sections, never invented citations.
        matches = [
            c
            for c in kb.chunks
            if c.document_id == document_id
            and c.section_id == section_id
            and c.effective_date <= requested_on
        ]
        if len(matches) != 1:
            raise PolicyUnavailable(f"{document_id}#{section_id}")
        sources[matches[0].citation] = matches[0]

    def rule(key: RuleKey, expected_type: type):
        decision = kb.resolver.resolve(key, context)
        decisions.append(decision)
        for citation in decision.citations:
            chunk = next(c for c in kb.chunks if c.citation == citation)
            sources[citation] = chunk
        if decision.status != "resolved" or type(decision.value) is not expected_type:
            raise PolicyUnavailable(key)
        return decision.value

    if facts is None:
        return result("not_found", "ORDER_NOT_FOUND", "Order not found.", "locate_order")
    if facts.order_id != request.order_id:
        raise ValueError("Verified facts must belong to the requested order")
    purchased_on = facts.purchased_at.astimezone(UTC).date()
    if requested_on > today or requested_on < purchased_on:
        missing = ("request_date_on_or_after_purchase_and_not_in_future",)
        return result(
            "insufficient_evidence",
            "INVALID_REQUEST_DATE",
            "The request date is outside the supported purchase-to-evaluation interval.",
            "clarify_evidence",
        )
    if (
        facts.region not in {"IN", "US", "DE"}
        or facts.account_tier not in {"standard", "premium", "enterprise"}
        or facts.status not in {"delivered", "shipped", "cancelled"}
        or facts.currency not in {"INR", "USD", "EUR"}
    ):
        missing = ("supported_verified_order_facts",)
        return result(
            "insufficient_evidence",
            "UNSUPPORTED_FACTS",
            "Stored order facts are outside the supported policy contract.",
            "escalate",
        )
    context = PolicyContext(
        as_of=requested_on,
        purchased_on=purchased_on,
        region=facts.region,
        tier=facts.account_tier,
        status=facts.status,
        defective=facts.verified_defective,
    )
    age = (requested_on - purchased_on).days
    try:
        cite("POL-REFUND", "RET-04")
        if rule("refund_once", bool) is not True or rule("approval_required", bool) is not True:
            raise PolicyUnavailable("refund_and_approval_safeguards")
        if facts.refunds:
            return result(
                "ineligible",
                "ALREADY_REFUNDED",
                "A prior cash refund, including a partial refund, consumes this order's allowance.",
                "no_refund",
            )
        if facts.operations:
            missing = ("existing_operation_reconciliation",)
            return result(
                "insufficient_evidence",
                "EXISTING_OPERATION",
                "An existing refund operation must be reviewed or resumed; do not start another.",
                "escalate",
            )
        if facts.status == "cancelled":
            cite("POL-CANCEL", "CAN-02")
            rule("restocking_fee_bps", int)
            missing = ("staff_verified_cancellation_settlement",)
            return result(
                "insufficient_evidence",
                "CANCELLED_SETTLEMENT_REVIEW",
                "Cancelled-order fees are waived, but settlement requires staff review; "
                "the policy does not grant automatic cash-refund eligibility.",
                "escalate",
            )
        if request.reason == "cancellation":
            if rule("cancel_allowed", bool) is not False:
                raise PolicyUnavailable("unsupported_cancellation_rule")
            return result(
                "ineligible",
                "CANCELLATION_UNAVAILABLE",
                "Ordinary cancellation is unavailable after dispatch.",
                "no_refund",
            )
        cite("POL-REFUND", "RET-01")
        if facts.status != "delivered":
            return result(
                "ineligible",
                "ORDER_NOT_DELIVERED",
                "Return and defect refunds require a delivered order.",
                "no_refund",
            )
        cite("POL-SHIPPING", "SHP-03")
        # Whole-order refunds only: partial or inconsistent shipment evidence needs review.
        if not facts.shipments or any(
            s.status != "delivered"
            or s.shipped_at is None
            or s.delivered_at is None
            or s.cancelled_at is not None
            or s.shipped_at < facts.purchased_at
            or s.delivered_at < s.shipped_at
            or s.delivered_at.astimezone(UTC).date() > requested_on
            for s in facts.shipments
        ):
            missing = ("consistent_completed_shipment_timestamps",)
            return result(
                "insufficient_evidence",
                "SHIPMENT_EVIDENCE_MISSING",
                "Completed delivery evidence is missing or inconsistent with the request date.",
                "clarify_evidence",
            )
        defect_path = facts.verified_defective or request.reason == "defect"
        if defect_path:
            cite("POL-DEFECT", "DEF-01")
            if not facts.verified_defective:
                missing = ("staff_verified_defect",)
                return result(
                    "insufficient_evidence",
                    "DEFECT_VERIFICATION_REQUIRED",
                    "A reported defect requires staff verification before a financial exception.",
                    "clarify_evidence",
                )
            window = rule("defect_window_days", int)
            if age > window:
                cite("POL-DEFECT", "DEF-03")
                warranty = rule("warranty_window_days", int)
                remedy = rule("warranty_remedy", str)
                if remedy != "repair_or_replacement":
                    raise PolicyUnavailable("unsupported_warranty_remedy")
                return result(
                    "ineligible",
                    "OUTSIDE_DEFECT_WINDOW",
                    f"Request age {age} days exceeds the {window}-day defect refund window. "
                    "Warranty review cannot authorize a cash refund.",
                    "warranty_review" if age <= warranty else "no_refund",
                )
        else:
            window = rule("return_window_days", int)
            if age > window:
                return result(
                    "ineligible",
                    "OUTSIDE_RETURN_WINDOW",
                    f"Request age {age} days exceeds the {window}-day ordinary return window.",
                    "no_refund",
                )
            if request.merchandise_condition == "unknown":
                missing = ("customer_reported_merchandise_condition",)
                return result(
                    "insufficient_evidence",
                    "MERCHANDISE_CONDITION_REQUIRED",
                    "An ordinary return requires unused merchandise; its condition is unknown.",
                    "clarify_evidence",
                )
            if request.merchandise_condition == "used":
                return result(
                    "ineligible",
                    "MERCHANDISE_USED",
                    "Ordinary returns require unused merchandise; no verified defect applies.",
                    "no_refund",
                )
        fee_bps = rule("restocking_fee_bps", int)
        if rule("rounding_mode", str) != "floor_net_minor_units":
            raise PolicyUnavailable("unsupported_rounding_mode")
        net = facts.total_minor * (10_000 - fee_bps) // 10_000
        if net <= 0:
            return result(
                "ineligible", "ZERO_NET_REFUND", "The rounded cash refund is zero.", "no_refund"
            )
        financial = FinancialBreakdown(
            original_amount_minor=facts.total_minor,
            restocking_rate_bps=fee_bps,
            restocking_fee_minor=facts.total_minor - net,
            eligible_refund_minor=net,
            currency=facts.currency,
        )
        conditions = ("Explicit human confirmation of the exact proposal is required.",)
        if not defect_path:
            conditions += ("Staff must verify returned merchandise is unused before execution.",)
        return result(
            "eligible",
            "ELIGIBLE_VERIFIED_DEFECT" if defect_path else "ELIGIBLE_RETURN",
            f"Within the applicable {window}-day window at age {age} days. "
            "This is a conditional refund proposal, not authorization or payment.",
            "request_human_review",
            conditions=conditions,
        )
    except PolicyUnavailable as exc:
        missing = (f"resolved_policy:{exc}",)
        return result(
            "insufficient_evidence",
            "POLICY_UNRESOLVED",
            "Policy authority is missing, conflicting or unsupported; staff review is required.",
            "escalate",
        )
