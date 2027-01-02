from datetime import datetime
from typing import Annotated, Literal

from pydantic import AwareDatetime, Field, StrictBool, StrictInt, StrictStr, model_validator

from app.tools.schemas import FinancialBreakdown, OrderID, ToolModel

Profile = Literal["recover", "exhaust", "before_commit", "compensate", "ambiguous"]
Phase = Literal[
    "awaiting_approval",
    "approved",
    "validating",
    "validated",
    "cancelled",
    "payment_pending",
    "reconciling",
    "succeeded",
    "recovered",
    "compensated",
    "failed",
    "escalated",
    "rejected",
    "expired",
    "stale",
]
Identifier = Annotated[StrictStr, Field(min_length=1, max_length=40)]


class SessionInput(ToolModel):
    account_id: Identifier


class SupportOrderInput(ToolModel):
    order_id: OrderID


class SessionView(ToolModel):
    session_id: Identifier
    conversation_id: Identifier
    account_id: Identifier | None = None
    expires_at: AwareDatetime
    chaos_enabled: StrictBool
    chaos_profile: Profile


class SessionCredentials(SessionView):
    session_token: StrictStr = Field(repr=False)
    human_approval_token: StrictStr = Field(repr=False)


class ChaosInput(ToolModel):
    enabled: StrictBool
    profile: Profile = "recover"
    confirmed: StrictBool


class ProposalInput(ToolModel):
    order_id: OrderID
    reason: Literal["return", "defect", "cancellation", "chaos_recovery"]
    merchandise_condition: Literal["unused", "used", "unknown"] = "unknown"


class ApprovalInput(ToolModel):
    proposal_id: Identifier
    confirmed: StrictBool
    inspection_confirmed: StrictBool = False


class RejectInput(ToolModel):
    proposal_id: Identifier
    confirmed: StrictBool


class RefundReview(ToolModel):
    request: ProposalInput
    financial: FinancialBreakdown
    policy_citations: tuple[StrictStr, ...]
    superseded_citations: tuple[StrictStr, ...] = ()
    quote_reference: StrictStr


class ReviewInput(ToolModel):
    request: ProposalInput
    quote_reference: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]


class ReviewSnapshot(ToolModel):
    order_id: OrderID
    product_name: StrictStr
    account_label: StrictStr
    quantity: StrictInt
    shipment_cancellation: StrictBool
    payment_destination: StrictStr | None = None


class ProposalView(ToolModel):
    proposal_id: Identifier
    operation_id: Identifier
    approval_id: Identifier
    conversation_id: Identifier
    revision: StrictInt
    order_id: OrderID | None = None
    status: Literal["pending", "approved", "rejected", "expired"]
    created_at: AwareDatetime
    expires_at: AwareDatetime
    fingerprint: StrictStr
    financial: FinancialBreakdown
    policy_citations: tuple[StrictStr, ...]
    superseded_citations: tuple[StrictStr, ...] = ()
    conditions: tuple[StrictStr, ...]
    requires_inspection: StrictBool
    idempotency_key: StrictStr = Field(repr=False)
    snapshot: ReviewSnapshot | None = None
    chaos_profile: Literal["off", "recover", "exhaust", "before_commit", "compensate", "ambiguous"]


class ResumeInput(ToolModel):
    proposal_id: Identifier


class ExecuteRefundInput(ToolModel):
    approved_operation_id: Identifier
    idempotency_key: Annotated[StrictStr, Field(min_length=16, max_length=128, repr=False)]


class Receipt(ToolModel):
    refund_id: Identifier
    order_id: OrderID
    amount_minor: Annotated[StrictInt, Field(gt=0)]
    currency: StrictStr
    provider_reference: StrictStr
    created_at: AwareDatetime


class ExecutionResult(ToolModel):
    operation_id: Identifier
    conversation_id: Identifier
    status: Literal[
        "succeeded", "recovered", "compensated", "failed", "escalated", "in_progress", "recoverable"
    ]
    phase: Phase
    summary: StrictStr
    receipt: Receipt | None = None
    lookup_attempts: StrictInt
    payment_attempts: StrictInt
    artificial_backoff_ms: StrictInt

    @model_validator(mode="after")
    def receipt_matches_outcome(self):
        if (self.status in {"succeeded", "recovered"}) != (self.receipt is not None):
            raise ValueError("Only settled outcomes have a receipt")
        return self


class OperationView(ToolModel):
    operation_id: Identifier
    conversation_id: Identifier
    phase: Phase
    approval_status: StrictStr
    proposal_id: Identifier
    outcome: ExecutionResult | None
    can_resume: StrictBool = False


class TraceEvent(ToolModel):
    event_id: Identifier
    operation_id: Identifier
    conversation_id: Identifier
    event_type: StrictStr
    created_at: datetime
    details: dict


class TraceView(ToolModel):
    operation_id: Identifier
    conversation_id: Identifier
    events: tuple[TraceEvent, ...]
    next_sequence: StrictInt | None = None


class ExecutionError(Exception):
    def __init__(self, code: str, message: str, status_code: int = 409):
        super().__init__(message)
        self.code = code
        self.status_code = status_code
