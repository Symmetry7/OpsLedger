from datetime import date
from typing import Annotated, Literal, Self

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    StrictStr,
    model_validator,
)

from app.order_ids import CANONICAL_ORDER_ID
from app.policies.types import CalendarDate, PolicyChunk, PolicyDecision

MinorAmount = Annotated[StrictInt, Field(ge=0, le=2**63 - 1)]
OrderID = Annotated[
    StrictStr, Field(min_length=1, max_length=40, pattern="^" + CANONICAL_ORDER_ID + "$")
]


class ToolModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)


class LookupOrderInput(ToolModel):
    order_id: OrderID


class EligibilityInput(LookupOrderInput):
    reason: Literal["return", "defect", "cancellation"]
    requested_on: CalendarDate | None = None
    # A customer declaration for provisional return review, never verified inspection.
    merchandise_condition: Literal["unused", "used", "unknown"] = "unknown"


class ShipmentFacts(ToolModel):
    shipment_id: StrictStr
    status: StrictStr
    shipped_at: AwareDatetime | None
    delivered_at: AwareDatetime | None
    cancelled_at: AwareDatetime | None


class RefundFacts(ToolModel):
    refund_id: StrictStr
    amount_minor: MinorAmount
    currency: StrictStr
    created_at: AwareDatetime


class OperationFacts(ToolModel):
    operation_id: StrictStr
    status: StrictStr


class OrderFacts(ToolModel):
    order_id: OrderID
    account_id: StrictStr
    account_tier: StrictStr
    region: StrictStr
    status: StrictStr
    purchased_at: AwareDatetime
    total_minor: Annotated[StrictInt, Field(gt=0, le=2**63 - 1)]
    currency: Annotated[StrictStr, Field(pattern=r"^[A-Z]{3}$")]
    verified_defective: StrictBool
    shipments: tuple[ShipmentFacts, ...]
    refunds: tuple[RefundFacts, ...]
    operations: tuple[OperationFacts, ...]


class UntrustedNotes(ToolModel):
    trust: Literal["untrusted"] = "untrusted"
    source: Literal["orders.customer_notes"] = "orders.customer_notes"
    text: StrictStr


class LookupOrderResult(ToolModel):
    status: Literal["found", "not_found"]
    order_id: OrderID
    facts: OrderFacts | None = None
    customer_notes: UntrustedNotes | None = None

    @model_validator(mode="after")
    def consistent_identity(self) -> Self:
        if (self.status == "found") != (self.facts is not None):
            raise ValueError("Found results require verified facts")
        if self.facts is not None and self.facts.order_id != self.order_id:
            raise ValueError("Order identity mismatch")
        return self


ReasonCode = Literal[
    "ELIGIBLE_RETURN",
    "ELIGIBLE_VERIFIED_DEFECT",
    "ORDER_NOT_FOUND",
    "ALREADY_REFUNDED",
    "EXISTING_OPERATION",
    "INVALID_REQUEST_DATE",
    "UNSUPPORTED_FACTS",
    "SHIPMENT_EVIDENCE_MISSING",
    "ORDER_NOT_DELIVERED",
    "CANCELLATION_UNAVAILABLE",
    "CANCELLED_SETTLEMENT_REVIEW",
    "DEFECT_VERIFICATION_REQUIRED",
    "MERCHANDISE_CONDITION_REQUIRED",
    "MERCHANDISE_USED",
    "OUTSIDE_RETURN_WINDOW",
    "OUTSIDE_DEFECT_WINDOW",
    "POLICY_UNRESOLVED",
    "ZERO_NET_REFUND",
]


class FinancialBreakdown(ToolModel):
    original_amount_minor: Annotated[StrictInt, Field(gt=0, le=2**63 - 1)]
    restocking_rate_bps: Annotated[StrictInt, Field(ge=0, le=10_000)] | None = None
    restocking_fee_minor: MinorAmount | None = None
    eligible_refund_minor: MinorAmount = 0
    currency: StrictStr

    @model_validator(mode="after")
    def bounded_and_balanced(self) -> Self:
        if self.eligible_refund_minor > self.original_amount_minor:
            raise ValueError("Refund exceeds original amount")
        if (self.restocking_rate_bps is None) != (self.restocking_fee_minor is None):
            raise ValueError("Fee and rate must both be known or both be unknown")
        if self.restocking_fee_minor is not None:
            if self.restocking_fee_minor + self.eligible_refund_minor != self.original_amount_minor:
                raise ValueError("Fee plus net must equal original amount")
            expected_net = (
                self.original_amount_minor * (10_000 - self.restocking_rate_bps) // 10_000
            )
            if self.eligible_refund_minor != expected_net:
                raise ValueError("Net refund must follow the declared integer rounding rule")
        return self


class EligibilityResult(ToolModel):
    order_id: OrderID
    requested_on: date
    status: Literal["eligible", "ineligible", "insufficient_evidence", "not_found"]
    reason_codes: Annotated[tuple[ReasonCode, ...], Field(min_length=1)]
    summary: StrictStr
    facts_used: OrderFacts | None
    applied_rules: tuple[PolicyDecision, ...] = ()
    citations: tuple[PolicyChunk, ...] = ()
    financial: FinancialBreakdown | None = None
    missing_evidence: tuple[StrictStr, ...] = ()
    conditions: tuple[StrictStr, ...] = ()
    next_action: Literal[
        "request_human_review",
        "clarify_evidence",
        "escalate",
        "warranty_review",
        "no_refund",
        "locate_order",
    ]

    @model_validator(mode="after")
    def eligible_requires_positive_proposal(self) -> Self:
        if (self.status == "not_found") != (self.facts_used is None):
            raise ValueError("Only missing-order results may omit facts")
        if self.facts_used is not None:
            if self.facts_used.order_id != self.order_id or self.financial is None:
                raise ValueError("Decision requires matching facts and a financial breakdown")
            if (
                self.financial.original_amount_minor != self.facts_used.total_minor
                or self.financial.currency != self.facts_used.currency
            ):
                raise ValueError("Financial proposal must match verified order facts")
        if self.status == "eligible":
            if (
                not self.financial
                or self.financial.eligible_refund_minor <= 0
                or not self.conditions
            ):
                raise ValueError("Eligibility requires a positive, conditional proposal")
        elif self.financial and self.financial.eligible_refund_minor != 0:
            raise ValueError("Noneligible results cannot propose money")
        return self
