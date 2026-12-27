"""Durable due times for sandbox campaign and rule jobs."""

import sqlalchemy as sa
from alembic import op

revision = "0030"
down_revision = "0029"


def upgrade() -> None:
    op.add_column("engagement_entries", sa.Column("due_at", sa.DateTime(timezone=True)))
    op.create_index(
        "ix_engagement_due",
        "engagement_entries",
        ["due_at"],
        postgresql_where=sa.text("due_at IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_engagement_due", table_name="engagement_entries")
    op.drop_column("engagement_entries", "due_at")
