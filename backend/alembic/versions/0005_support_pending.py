"""Persist the outstanding support question for resumable clarification."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("agent_states", sa.Column("pending", sa.JSON()))


def downgrade():
    op.drop_column("agent_states", "pending")
