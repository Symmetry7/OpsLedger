from datetime import datetime

from sqlalchemy import JSON, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models import UTCDateTime


class AgentState(Base):
    __tablename__ = "agent_states"
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), primary_key=True)
    request: Mapped[dict] = mapped_column(JSON, default=dict)
    last_intent: Mapped[str] = mapped_column(
        String(32), default="clarification", server_default="clarification"
    )
    pending: Mapped[dict | None] = mapped_column(JSON)
    proposal_id: Mapped[str | None] = mapped_column(ForeignKey("refund_proposals.id"))
    lease_token: Mapped[str | None] = mapped_column(String(40))
    lease_until: Mapped[datetime | None] = mapped_column(UTCDateTime)
    __table_args__ = (
        CheckConstraint(
            "(lease_token IS NULL AND lease_until IS NULL) OR "
            "(lease_token IS NOT NULL AND lease_until IS NOT NULL)",
            name="lease",
        ),
    )


class AgentRun(Base):
    __tablename__ = "agent_runs"
    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    conversation_id: Mapped[str] = mapped_column(ForeignKey("conversations.id"), index=True)
    request_id: Mapped[str] = mapped_column(String(64))
    request_digest: Mapped[str] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(30), default="running")
    reserved_tokens: Mapped[int] = mapped_column(Integer)
    charged_tokens: Mapped[int] = mapped_column(Integer)
    events: Mapped[list] = mapped_column(JSON, default=list)
    response: Mapped[dict | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime)
    finished_at: Mapped[datetime | None] = mapped_column(UTCDateTime)
    __table_args__ = (
        UniqueConstraint("conversation_id", "request_id"),
        CheckConstraint("reserved_tokens >= 0 AND charged_tokens >= 0", name="tokens"),
        CheckConstraint("length(request_digest) = 64", name="digest"),
    )


class AgentQuota(Base):
    __tablename__ = "agent_quotas"
    bucket: Mapped[str] = mapped_column(String(120), primary_key=True)
    requests: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (CheckConstraint("requests >= 0", name="requests"),)
