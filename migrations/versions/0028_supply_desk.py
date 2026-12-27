"""supply_desk

Revision ID: 0028
Revises: 0027
Create Date: 2026-12-27 13:30:56.786434

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0028"
down_revision: str | Sequence[str] | None = "0027"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "supply_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("target", sa.Uuid(), nullable=False),
        sa.Column("slot", sa.String(), nullable=True),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "slot"),
    )
    op.create_index(
        op.f("ix_supply_entries_outlet"), "supply_entries", ["outlet"], unique=False
    )
    op.add_column(
        "purchase_orders",
        sa.Column("returned_g", sa.Integer(), server_default="0", nullable=False),
    )
    op.execute("UPDATE purchase_orders SET returned_g=grams WHERE state='returned'")
    op.create_check_constraint(
        "valid_bulk_return",
        "purchase_orders",
        "returned_g>=0 AND returned_g+remaining<=grams",
    )
    op.execute(
        "CREATE TRIGGER supply_history_immutable BEFORE UPDATE OR DELETE ON supply_entries FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM supply_entries) THEN RAISE EXCEPTION 'Preserve supply history. Restore a verified backup or fix forward.'; END IF; END $$"
    )
    op.drop_constraint("valid_bulk_return", "purchase_orders", type_="check")
    op.drop_column("purchase_orders", "returned_g")
    op.drop_index(op.f("ix_supply_entries_outlet"), table_name="supply_entries")
    op.drop_table("supply_entries")
