from datetime import datetime
from typing import Annotated, Literal
from uuid import uuid4

from pydantic import AwareDatetime, Field, StrictBool, StrictInt, StrictStr, model_validator

from app.execution.schemas import ExecutionResult, ProposalInput, ProposalView, Receipt
from app.tools.schemas import OrderID, RefundFacts, ShipmentFacts, ToolModel


class ChatInput(ToolModel):
    request_id: Annotated[StrictStr, Field(min_length=8, max_length=64, pattern=r"^[\w-]+$")] = (
        Field(default_factory=lambda: uuid4().hex)
    )
    message: Annotated[StrictStr, Field(min_length=1, max_length=4000)]
    request_update: ProposalInput | None = None
    resume_approved: StrictBool = False

    @model_validator(mode="after")
    def resume_has_no_new_intent(self):
        if self.resume_approved and (
            self.message != "Resume approved refund." or self.request_update is not None
        ):
            raise ValueError("Resume uses the fixed control message and no request change")
        return self


class SearchPolicyInput(ToolModel):
    query: Annotated[StrictStr, Field(min_length=1, max_length=300)]
    top_k: Annotated[StrictInt, Field(ge=1, le=5)] = 3


class NoArguments(ToolModel):
    pass


class Citation(ToolModel):
    citation: StrictStr
    document_id: StrictStr
    document_title: StrictStr
    section_id: StrictStr
    section_text: StrictStr
    policy_version: StrictStr
    effective_date: datetime | StrictStr


class ModelUsage(ToolModel):
    provider: StrictStr
    model: StrictStr
    source: Literal["live", "mock"]
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    thinking_tokens: int | None = None
    cached_input_tokens: int | None = None
    provider_reported_cost_usd: StrictStr | None = None
    estimated_cost_usd: StrictStr | None = None
    duration_ms: float


class ChatResponse(ToolModel):
    response_source: Literal["agent", "conversation"] = "agent"
    conversation_id: StrictStr
    run_id: StrictStr
    status: Literal[
        "answered",
        "clarification",
        "approval_required",
        "resolved",
        "abstained",
        "refused",
        "escalated",
        "provider_unavailable",
        "limit_exceeded",
        "in_progress",
    ]
    assistant_response: StrictStr
    citations: tuple[Citation, ...] = ()
    approval_proposal: ProposalView | None = None
    operation_status: ExecutionResult | None = None
    security_warnings: tuple[StrictStr, ...] = ()
    trace_reference: StrictStr
    model_usage: tuple[ModelUsage, ...] = ()
    duration_ms: float
    error_code: StrictStr | None = None
    intent: StrictStr | None = None
    message_sequence: StrictInt | None = None
    ticket_usage: dict = Field(default_factory=dict)


class AgentTrace(ToolModel):
    run_id: StrictStr
    conversation_id: StrictStr
    status: StrictStr
    events: tuple[dict, ...]


class HistoryMessage(ToolModel):
    message_id: StrictStr
    sequence: StrictInt
    role: Literal["user", "assistant", "tool"]
    content: StrictStr
    created_at: AwareDatetime
    citations: tuple[Citation, ...] = ()


class SupportOrder(ToolModel):
    id: StrictStr
    product_name: StrictStr
    quantity: StrictInt = 1
    sku: StrictStr = ""
    account_tier: StrictStr = ""
    purchased_at: AwareDatetime | None = None
    total_minor: StrictInt | None = None
    currency: StrictStr = ""
    verified_defective: bool = False
    flagged_note: StrictStr | None = None
    status: StrictStr
    shipments: tuple[ShipmentFacts, ...]
    refunds: tuple[RefundFacts, ...]


class ScopedOrderRow(ToolModel):
    id: OrderID
    product_name: StrictStr
    sku: StrictStr
    account_id: StrictStr
    region: StrictStr
    status: StrictStr
    shipment_status: StrictStr | None
    total_minor: StrictInt
    currency: StrictStr
    refund_amount_minor: StrictInt | None


class ConversationView(ToolModel):
    conversation_id: StrictStr
    active_order_id: StrictStr | None
    active_order: SupportOrder | None = None
    account_id: StrictStr | None = None
    status: Literal["open", "resolved", "escalated"]
    messages: tuple[HistoryMessage, ...]
    next_sequence: StrictInt | None = None
    current_proposal: ProposalView | None = None
    latest_response: ChatResponse | None = None
    active_run: AgentTrace | None = None
    receipts: tuple[Receipt, ...] = ()
