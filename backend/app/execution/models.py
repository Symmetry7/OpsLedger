from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Integer,
    String,
    UniqueConstraint,
    event,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models import MinorUnits, UTCDateTime


class OperatorSession(Base):
    __tablename__ = "operator_sessions"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), unique=True)
    token_digest: Mapped[str] = mapped_column(String(64), unique=True)
    human_digest: Mapped[str] = mapped_column(String(64), unique=True)
    chaos_enabled: Mapped[bool] = mapped_column(Boolean, default=False)
    chaos_profile: Mapped[str] = mapped_column(String(30), default="recover")
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    __table_args__ = (CheckConstraint("expires_at > created_at", name="expiry"),)


class RefundProposal(Base):
    __tablename__ = "refund_proposals"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), index=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("operator_sessions.id"))
    revision: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON)
    fingerprint: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    expires_at: Mapped[datetime] = mapped_column(UTCDateTime)
    __table_args__ = (
        UniqueConstraint("operation_id", "revision"),
        CheckConstraint("revision > 0", name="revision"),
        CheckConstraint("expires_at > created_at", name="expiry"),
        CheckConstraint("length(fingerprint) = 64", name="fingerprint"),
    )


class ExecutionState(Base):
    __tablename__ = "execution_states"
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), primary_key=True)
    proposal_id: Mapped[str] = mapped_column(ForeignKey("refund_proposals.id"), unique=True)
    phase: Mapped[str] = mapped_column(String(30), default="awaiting_approval")
    chaos_profile: Mapped[str] = mapped_column(String(30), default="off")
    lease_token: Mapped[str | None] = mapped_column(String(40))
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    deadline_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    lookup_attempts: Mapped[int] = mapped_column(Integer, default=0)
    recovered: Mapped[bool] = mapped_column(Boolean, default=False)
    backoff_ms: Mapped[int] = mapped_column(Integer, default=0)
    resume_count: Mapped[int] = mapped_column(Integer, default=0)
    shipment_snapshot: Mapped[dict | None] = mapped_column(JSON)
    __table_args__ = (
        CheckConstraint(
            "phase IN ('awaiting_approval','approved','validating','validated','cancelled',"
            "'payment_pending',"
            "'reconciling','succeeded','recovered','compensated','failed','escalated','rejected',"
            "'expired','stale')",
            name="phase",
        ),
        CheckConstraint(
            "lookup_attempts >= 0 AND backoff_ms >= 0 AND resume_count >= 0", name="counters"
        ),
        CheckConstraint(
            "(lease_token IS NULL AND lease_until IS NULL) OR "
            "(lease_token IS NOT NULL AND lease_until IS NOT NULL)",
            name="lease",
        ),
    )


class SimulatedPayment(Base):
    __tablename__ = "simulated_payments"
    operation_id: Mapped[str] = mapped_column(ForeignKey("operations.id"), primary_key=True)
    order_id: Mapped[str] = mapped_column(String(40), unique=True)
    amount_minor: Mapped[int] = mapped_column(MinorUnits)
    order_total_minor: Mapped[int] = mapped_column(MinorUnits)
    currency: Mapped[str] = mapped_column(String(3))
    state: Mapped[str] = mapped_column(String(20), default="ready")
    attempt_count: Mapped[int] = mapped_column(Integer, default=0)
    receipt_reference: Mapped[str | None] = mapped_column(String(80), unique=True)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    __table_args__ = (
        CheckConstraint("state IN ('ready','committed','absent','unknown','voided')", name="state"),
        CheckConstraint(
            "amount_minor > 0 AND amount_minor <= order_total_minor "
            "AND amount_minor = CAST(amount_minor AS BIGINT)",
            name="amount",
        ),
        ForeignKeyConstraint(
            ["order_id", "order_total_minor", "currency"],
            ["orders.id", "orders.total_minor", "orders.currency"],
            name="fk_simulated_payment_snapshot",
        ),
        ForeignKeyConstraint(
            ["operation_id", "order_id"],
            ["operations.id", "operations.order_id"],
            name="fk_simulated_payment_operation_order",
        ),
        CheckConstraint("attempt_count >= 0", name="attempts"),
        CheckConstraint(
            "(state = 'committed' AND receipt_reference IS NOT NULL) OR "
            "(state != 'committed' AND receipt_reference IS NULL)",
            name="receipt",
        ),
    )


@event.listens_for(RefundProposal, "before_update")
def immutable_proposal(_mapper, _connection, _target):
    raise ValueError("Refund proposals are immutable; create a new revision")
