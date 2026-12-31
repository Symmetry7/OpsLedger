"""Durable demo capabilities, immutable proposal revisions and simulated service checkpoints."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "operator_sessions",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column(
            "conversation_id",
            sa.String(40),
            sa.ForeignKey("conversations.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("token_digest", sa.String(64), nullable=False, unique=True),
        sa.Column("human_digest", sa.String(64), nullable=False, unique=True),
        sa.Column("chaos_enabled", sa.Boolean(), nullable=False),
        sa.Column("chaos_profile", sa.String(30), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name="expiry"),
    )
    op.create_table(
        "refund_proposals",
        sa.Column("id", sa.String(40), primary_key=True),
        sa.Column("operation_id", sa.String(40), sa.ForeignKey("operations.id"), nullable=False),
        sa.Column(
            "session_id", sa.String(40), sa.ForeignKey("operator_sessions.id"), nullable=False
        ),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("operation_id", "revision"),
        sa.CheckConstraint("revision > 0", name="revision"),
        sa.CheckConstraint("expires_at > created_at", name="expiry"),
        sa.CheckConstraint("length(fingerprint) = 64", name="fingerprint"),
    )
    op.create_index("ix_refund_proposals_operation_id", "refund_proposals", ["operation_id"])
    op.create_table(
        "execution_states",
        sa.Column("operation_id", sa.String(40), sa.ForeignKey("operations.id"), primary_key=True),
        sa.Column(
            "proposal_id",
            sa.String(40),
            sa.ForeignKey("refund_proposals.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("phase", sa.String(30), nullable=False),
        sa.Column("chaos_profile", sa.String(30), nullable=False),
        sa.Column("lease_token", sa.String(40)),
        sa.Column("lease_until", sa.DateTime(timezone=True)),
        sa.Column("deadline_at", sa.DateTime(timezone=True)),
        sa.Column("lookup_attempts", sa.Integer(), nullable=False),
        sa.Column("recovered", sa.Boolean(), nullable=False),
        sa.Column("backoff_ms", sa.Integer(), nullable=False),
        sa.Column("resume_count", sa.Integer(), nullable=False),
        sa.Column("shipment_snapshot", sa.JSON()),
        sa.CheckConstraint(
            "phase IN ('awaiting_approval','approved','validating','validated','cancelled',"
            "'payment_pending',"
            "'reconciling','succeeded','recovered','compensated','failed','escalated','rejected',"
            "'expired','stale')",
            name="phase",
        ),
        sa.CheckConstraint(
            "lookup_attempts >= 0 AND backoff_ms >= 0 AND resume_count >= 0", name="counters"
        ),
        sa.CheckConstraint(
            "(lease_token IS NULL AND lease_until IS NULL) OR "
            "(lease_token IS NOT NULL AND lease_until IS NOT NULL)",
            name="lease",
        ),
    )
    op.create_table(
        "simulated_payments",
        sa.Column("operation_id", sa.String(40), sa.ForeignKey("operations.id"), primary_key=True),
        sa.Column("order_id", sa.String(40), nullable=False, unique=True),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("order_total_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("state", sa.String(20), nullable=False),
        sa.Column("attempt_count", sa.Integer(), nullable=False),
        sa.Column("receipt_reference", sa.String(80), unique=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "state IN ('ready','committed','absent','unknown','voided')", name="state"
        ),
        sa.CheckConstraint(
            "amount_minor > 0 AND amount_minor <= order_total_minor "
            "AND amount_minor = CAST(amount_minor AS BIGINT)",
            name="amount",
        ),
        sa.ForeignKeyConstraint(
            ["order_id", "order_total_minor", "currency"],
            ["orders.id", "orders.total_minor", "orders.currency"],
            name="fk_simulated_payment_snapshot",
        ),
        sa.ForeignKeyConstraint(
            ["operation_id", "order_id"],
            ["operations.id", "operations.order_id"],
            name="fk_simulated_payment_operation_order",
        ),
        sa.CheckConstraint("attempt_count >= 0", name="attempts"),
        sa.CheckConstraint(
            "(state = 'committed' AND receipt_reference IS NOT NULL) OR "
            "(state != 'committed' AND receipt_reference IS NULL)",
            name="receipt",
        ),
    )


def downgrade():
    for table in (
        "simulated_payments",
        "execution_states",
        "refund_proposals",
        "operator_sessions",
    ):
        op.drop_table(table)
