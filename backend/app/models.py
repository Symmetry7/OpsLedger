"""Relational state only. Approval, policy and execution behavior belong to later phases."""

from datetime import UTC, datetime

from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import TypeDecorator

from app.db import Base


def utcnow() -> datetime:
    return datetime.now(UTC)


class MinorUnits(TypeDecorator):
    """Reject floats, booleans and out-of-range values before sending money to the DB."""

    impl = BigInteger
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None and (type(value) is not int or not -(2**63) <= value < 2**63):
            raise ValueError("Money must be an integer in signed 64-bit minor units")
        return value


class UTCDateTime(TypeDecorator):
    """SQLite drops timezone info; persist UTC and restore it on reads on both databases."""

    impl = DateTime(timezone=True)
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is not None:
            if value.tzinfo is None:
                raise ValueError("Timestamps must include a timezone")
            return value.astimezone(UTC)
        return value

    def process_result_value(self, value, dialect):
        if value is not None:
            return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        return value


class Account(Base):
    __tablename__ = "accounts"
    __table_args__ = (
        CheckConstraint("tier IN ('standard', 'premium', 'enterprise')", name="tier"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    tier: Mapped[str] = mapped_column(String(20))
    region: Mapped[str] = mapped_column(String(10))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    orders: Mapped[list["Order"]] = relationship(back_populates="account")
    conversations: Mapped[list["Conversation"]] = relationship(back_populates="account")


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (
        CheckConstraint(
            "total_minor > 0 AND total_minor = CAST(total_minor AS BIGINT)", name="positive_total"
        ),
        CheckConstraint("quantity > 0", name="positive_quantity"),
        CheckConstraint("length(currency) = 3 AND currency = upper(currency)", name="currency"),
        CheckConstraint("status IN ('delivered', 'cancelled', 'shipped')", name="status"),
        CheckConstraint(
            "chaos_scenario IS NULL OR chaos_scenario IN "
            "('lookup_503', 'shipment_cancel_refund_timeout')",
            name="chaos_scenario",
        ),
        UniqueConstraint("id", "total_minor", "currency", name="uq_orders_refund_snapshot"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    product_name: Mapped[str] = mapped_column(String(160))
    sku: Mapped[str] = mapped_column(String(60))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    total_minor: Mapped[int] = mapped_column(MinorUnits)
    currency: Mapped[str] = mapped_column(String(3))
    status: Mapped[str] = mapped_column(String(20), index=True)
    purchased_at: Mapped[datetime] = mapped_column(UTCDateTime, index=True)
    region: Mapped[str] = mapped_column(String(10))
    is_defective: Mapped[bool] = mapped_column(Boolean, default=False)
    customer_notes: Mapped[str] = mapped_column(Text, default="")
    chaos_scenario: Mapped[str | None] = mapped_column(String(40))
    account: Mapped[Account] = relationship(back_populates="orders")
    shipments: Mapped[list["Shipment"]] = relationship(back_populates="order")
    refunds: Mapped[list["Refund"]] = relationship(back_populates="order")
    operations: Mapped[list["Operation"]] = relationship(back_populates="order")


class Shipment(Base):
    __tablename__ = "shipments"
    __table_args__ = (
        CheckConstraint("status IN ('delivered', 'cancelled', 'in_transit')", name="status"),
        CheckConstraint(
            "delivered_at IS NULL OR (shipped_at IS NOT NULL AND delivered_at >= shipped_at)",
            name="delivery_after_shipping",
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), index=True)
    carrier: Mapped[str] = mapped_column(String(80))
    tracking_number: Mapped[str] = mapped_column(String(80), unique=True)
    status: Mapped[str] = mapped_column(String(20))
    shipped_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    delivered_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    cancelled_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    order: Mapped[Order] = relationship(back_populates="shipments")


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("status IN ('open', 'resolved', 'escalated')", name="status"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    account_id: Mapped[str] = mapped_column(ForeignKey("accounts.id"), index=True)
    order_id: Mapped[str | None] = mapped_column(ForeignKey("orders.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="open")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    account: Mapped[Account] = relationship(back_populates="conversations")
    order: Mapped[Order | None] = relationship()
    messages: Mapped[list["Message"]] = relationship(
        back_populates="conversation", order_by="Message.sequence"
    )
    operations: Mapped[list["Operation"]] = relationship(back_populates="conversation")


class Message(Base):
    __tablename__ = "messages"
    __table_args__ = (
        UniqueConstraint("conversation_id", "sequence"),
        CheckConstraint("sequence > 0", name="positive_sequence"),
        CheckConstraint("role IN ('user', 'assistant', 'tool')", name="role"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    sequence: Mapped[int] = mapped_column(Integer)
    role: Mapped[str] = mapped_column(String(20))
    content: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    conversation: Mapped[Conversation] = relationship(back_populates="messages")


class Operation(Base):
    __tablename__ = "operations"
    __table_args__ = (
        # One durable refund operation per order; retries must resume that same operation.
        UniqueConstraint("order_id", "kind"),
        UniqueConstraint("id", "order_id", name="uq_operations_order_identity"),
        CheckConstraint("kind = 'refund'", name="kind"),
        CheckConstraint(
            "status IN ('pending_approval', 'running', 'succeeded', 'failed', 'escalated')",
            name="status",
        ),
        CheckConstraint("attempt_count >= 0", name="attempt_count"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    order_id: Mapped[str] = mapped_column(ForeignKey("orders.id"), index=True)
    conversation_id: Mapped[str | None] = mapped_column(ForeignKey("conversations.id"), index=True)
    kind: Mapped[str] = mapped_column(String(20), default="refund")
    status: Mapped[str] = mapped_column(String(20), default="pending_approval")
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    last_error_code: Mapped[str | None] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, onupdate=utcnow)
    order: Mapped[Order] = relationship(back_populates="operations")
    conversation: Mapped[Conversation | None] = relationship(back_populates="operations")
    approval: Mapped["PendingApproval | None"] = relationship(back_populates="operation")
    idempotency_record: Mapped["IdempotencyRecord | None"] = relationship(
        back_populates="operation"
    )
    refund: Mapped["Refund | None"] = relationship(
        back_populates="operation",
        foreign_keys="Refund.operation_id",
        primaryjoin="Operation.id == Refund.operation_id",
    )
    audit_events: Mapped[list["AuditEvent"]] = relationship(back_populates="operation")


class PendingApproval(Base):
    __tablename__ = "pending_approvals"
    __table_args__ = (
        CheckConstraint("status IN ('pending', 'approved', 'rejected', 'expired')", name="status"),
        CheckConstraint(
            "proposed_amount_minor > 0 "
            "AND proposed_amount_minor = CAST(proposed_amount_minor AS BIGINT)",
            name="positive_amount",
        ),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint(
            "(status IN ('pending', 'expired') AND decided_at IS NULL AND decided_by IS NULL) "
            "OR (status IN ('approved', 'rejected') AND decided_at IS NOT NULL "
            "AND decided_by IS NOT NULL)",
            name="decision_metadata",
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), unique=True)
    proposed_amount_minor: Mapped[int] = mapped_column(MinorUnits)
    currency: Mapped[str] = mapped_column(String(3))
    policy_reference: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(20), default="pending")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    decided_by: Mapped[str | None] = mapped_column(String(120))
    operation: Mapped[Operation] = relationship(back_populates="approval")


class IdempotencyRecord(Base):
    __tablename__ = "idempotency_records"
    __table_args__ = (
        CheckConstraint("length(key) > 0", name="nonempty_key"),
        CheckConstraint("length(request_fingerprint) = 64", name="fingerprint_length"),
        CheckConstraint("status IN ('reserved', 'completed')", name="status"),
    )

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), unique=True)
    request_fingerprint: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="reserved")
    response_snapshot: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    operation: Mapped[Operation] = relationship(back_populates="idempotency_record")


class Refund(Base):
    __tablename__ = "refunds"
    __table_args__ = (
        UniqueConstraint("order_id"),
        UniqueConstraint("operation_id"),
        ForeignKeyConstraint(
            ["order_id", "order_total_minor", "currency"],
            ["orders.id", "orders.total_minor", "orders.currency"],
            name="fk_refunds_order_snapshot",
        ),
        ForeignKeyConstraint(
            ["operation_id", "order_id"],
            ["operations.id", "operations.order_id"],
            name="fk_refunds_operation_order",
        ),
        CheckConstraint(
            "amount_minor > 0 AND amount_minor <= order_total_minor "
            "AND amount_minor = CAST(amount_minor AS BIGINT)",
            name="amount",
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(40))
    operation_id: Mapped[str] = mapped_column(String(40))
    amount_minor: Mapped[int] = mapped_column(MinorUnits)
    order_total_minor: Mapped[int] = mapped_column(MinorUnits)
    currency: Mapped[str] = mapped_column(String(3))
    reason: Mapped[str] = mapped_column(String(250))
    provider_reference: Mapped[str] = mapped_column(String(120), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    order: Mapped[Order] = relationship(back_populates="refunds")
    operation: Mapped[Operation] = relationship(
        back_populates="refund",
        foreign_keys=[operation_id],
        primaryjoin="Operation.id == Refund.operation_id",
    )


class AuditEvent(Base):
    __tablename__ = "audit_events"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    operation_id: Mapped[str | None] = mapped_column(ForeignKey("operations.id"), index=True)
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    actor: Mapped[str] = mapped_column(String(120))
    details: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow, index=True)
    operation: Mapped[Operation | None] = relationship(back_populates="audit_events")
