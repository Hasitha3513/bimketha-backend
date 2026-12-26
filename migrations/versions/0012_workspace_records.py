"""workspace records operations and immutable revisions

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-27 01:38:32.755879

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "workspace_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("maker", sa.Uuid(), nullable=False),
        sa.Column("assignee", sa.Uuid(), nullable=False),
        sa.Column("due", sa.Date(), nullable=False),
        sa.Column("evidence", sa.String(), nullable=False),
        sa.Column("fields", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("source", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "assessment", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("options", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("result", sa.Uuid(), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("archived_from", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["assignee"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["maker"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_workspace_records_outlet"),
        "workspace_records",
        ["outlet"],
        unique=False,
    )
    op.create_table(
        "workspace_revisions",
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("target", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("command", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("actor", "key"),
        sa.UniqueConstraint("target", "version"),
    )
    op.create_table(
        "operations_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("reference", sa.String(), nullable=False),
        sa.Column("maker", sa.Uuid(), nullable=False),
        sa.Column("parent", sa.Uuid(), nullable=True),
        sa.Column("origin", sa.Uuid(), nullable=True),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("remaining", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.CheckConstraint("amount >= 0 AND remaining BETWEEN 0 AND amount"),
        sa.ForeignKeyConstraint(
            ["maker"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["origin"],
            ["workspace_records.id"],
        ),
        sa.ForeignKeyConstraint(
            ["parent"],
            ["operations_items.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("origin"),
        sa.UniqueConstraint("outlet", "kind", "reference"),
    )
    op.create_index(
        op.f("ix_operations_items_outlet"), "operations_items", ["outlet"], unique=False
    )

    op.execute(
        "CREATE TRIGGER immutable_revision BEFORE UPDATE OR DELETE ON workspace_revisions FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )

    op.execute("""
        CREATE FUNCTION protect_operations_posting() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          IF TG_OP = 'UPDATE' AND OLD.kind IN ('invoice','bill')
             AND NEW.version = OLD.version + 1
             AND (to_jsonb(NEW) - 'version' - 'remaining') =
                 (to_jsonb(OLD) - 'version' - 'remaining') THEN
            RETURN NEW;
          END IF;
          RAISE EXCEPTION 'Posted operations are immutable';
        END $$""")
    op.execute("""
        CREATE TRIGGER immutable_posting BEFORE UPDATE OR DELETE ON operations_items
        FOR EACH ROW WHEN (OLD.state = 'posted')
        EXECUTE FUNCTION protect_operations_posting()""")


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_operations_items_outlet"), table_name="operations_items")
    op.drop_table("operations_items")
    op.execute("DROP FUNCTION protect_operations_posting()")
    op.drop_table("workspace_revisions")
    op.drop_index(op.f("ix_workspace_records_outlet"), table_name="workspace_records")
    op.drop_table("workspace_records")
