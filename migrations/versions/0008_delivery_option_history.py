"""delivery option history

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-27 00:16:12.482556

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0008"
down_revision: str | Sequence[str] | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "delivery_option_revisions",
        sa.Column("option_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["option_id"],
            ["delivery_options.id"],
        ),
        sa.PrimaryKeyConstraint("option_id", "version"),
        sa.UniqueConstraint("actor", "key"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("delivery_option_revisions")
