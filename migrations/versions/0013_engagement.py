"""engagement

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-27 03:46:30.231803

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "engagement_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("parent", sa.Uuid(), nullable=True),
        sa.Column("slot", sa.String(), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("version>0"),
        sa.ForeignKeyConstraint(
            ["owner"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["parent"],
            ["engagement_entries.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "kind", "slot"),
    )
    op.create_index(
        op.f("ix_engagement_entries_outlet"),
        "engagement_entries",
        ["outlet"],
        unique=False,
    )
    op.create_index(
        op.f("ix_engagement_entries_owner"),
        "engagement_entries",
        ["owner"],
        unique=False,
    )
    op.create_table(
        "engagement_history",
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("target", sa.Uuid(), nullable=False),
        sa.Column("command", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["target"],
            ["engagement_entries.id"],
        ),
        sa.PrimaryKeyConstraint("actor", "key"),
    )
    op.create_index(
        op.f("ix_engagement_history_target"),
        "engagement_history",
        ["target"],
        unique=False,
    )

    op.execute(
        "CREATE TRIGGER immutable_history BEFORE UPDATE OR DELETE ON engagement_history FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_engagement_history_target"), table_name="engagement_history")
    op.drop_table("engagement_history")
    op.drop_index(op.f("ix_engagement_entries_owner"), table_name="engagement_entries")
    op.drop_index(op.f("ix_engagement_entries_outlet"), table_name="engagement_entries")
    op.drop_table("engagement_entries")
