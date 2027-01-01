"""Add derived policy embeddings; preserve every existing business table.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    postgres = op.get_bind().dialect.name == "postgresql"
    if postgres:
        op.execute("CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public")
    # 384 was measured from the pinned MiniLM ONNX output, not inferred from its name.
    op.create_table(
        "policy_embeddings",
        sa.Column("citation", sa.String(120), primary_key=True),
        sa.Column("document_id", sa.String(40), nullable=False),
        sa.Column("section_id", sa.String(40), nullable=False),
        sa.Column("policy_version", sa.String(40), nullable=False),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("content_hash", sa.String(64), nullable=False),
        sa.Column("model_id", sa.String(160), nullable=False),
        sa.Column("model_revision", sa.String(80), nullable=False),
        sa.Column("embedding", VECTOR(384) if postgres else sa.JSON(), nullable=False),
        sa.Column("indexed_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.add_column(
        "agent_states",
        sa.Column("last_intent", sa.String(32), nullable=False, server_default="clarification"),
    )


def downgrade():
    op.drop_column("agent_states", "last_intent")
    op.drop_table("policy_embeddings")
    # Never drop a shared database extension or any business/financial table.
