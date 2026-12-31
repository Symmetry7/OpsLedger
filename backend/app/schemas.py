from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

from app.tools.schemas import OrderFacts

OrderStatus = Literal["delivered", "cancelled", "shipped"]


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class AccountRead(ReadModel):
    id: str
    name: str
    tier: Literal["standard", "premium", "enterprise"]
    region: str


class OrderRead(ReadModel):
    id: str
    account_id: str
    product_name: str
    sku: str
    quantity: int
    total_minor: int
    currency: str
    status: OrderStatus
    purchased_at: datetime
    region: str
    is_defective: bool
    customer_notes: str
    chaos_scenario: str | None


class ShipmentRead(ReadModel):
    id: str
    order_id: str
    carrier: str
    tracking_number: str
    status: Literal["delivered", "cancelled", "in_transit"]
    shipped_at: datetime | None
    delivered_at: datetime | None
    cancelled_at: datetime | None


class RefundRead(ReadModel):
    id: str
    order_id: str
    operation_id: str
    amount_minor: int
    currency: str
    reason: str
    provider_reference: str
    created_at: datetime


class OrderDetail(OrderRead):
    account: AccountRead
    shipments: list[ShipmentRead]
    refunds: list[RefundRead]
    verified_facts: OrderFacts
    customer_notes_trust: Literal["untrusted"] = "untrusted"
