"""Policy-only derived index. No order, account or financial authority is stored here."""

from datetime import date, datetime

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import JSON, Date, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models import UTCDateTime

# Measured from the pinned ONNX artifact on 2027-01-02; ingestion also checks output.
EMBEDDING_DIMENSIONS = 384


class PolicyEmbedding(Base):
    __tablename__ = "policy_embeddings"
    citation: Mapped[str] = mapped_column(String(120), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(40))
    section_id: Mapped[str] = mapped_column(String(40))
    policy_version: Mapped[str] = mapped_column(String(40))
    effective_date: Mapped[date] = mapped_column(Date)
    content: Mapped[str] = mapped_column(Text)
    content_hash: Mapped[str] = mapped_column(String(64))
    model_id: Mapped[str] = mapped_column(String(160))
    model_revision: Mapped[str] = mapped_column(String(80))
    embedding: Mapped[list[float]] = mapped_column(
        VECTOR(EMBEDDING_DIMENSIONS).with_variant(JSON(), "sqlite")
    )
    indexed_at: Mapped[datetime] = mapped_column(UTCDateTime)
