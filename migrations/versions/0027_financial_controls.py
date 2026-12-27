"""financial_controls

Revision ID: 0027
Revises: 0026
Create Date: 2026-12-27 12:58:27.454311

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0027"
down_revision: str | Sequence[str] | None = "0026"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "finance_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("slot", sa.String(), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("target", sa.Uuid(), nullable=True),
        sa.Column("command", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("actor", "key"),
        sa.UniqueConstraint("outlet", "slot"),
    )
    op.create_index(
        op.f("ix_finance_events_outlet"), "finance_events", ["outlet"], unique=False
    )
    op.drop_constraint(
        op.f("finance_journals_reversal_of_key"), "finance_journals", type_="unique"
    )
    op.add_column("payment_refunds", sa.Column("line", sa.Integer(), nullable=True))
    op.add_column("payment_refunds", sa.Column("units", sa.Integer(), nullable=True))
    op.add_column(
        "payment_refunds",
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=True),
    )
    op.add_column("payments", sa.Column("evidence", sa.String(), nullable=True))
    op.add_column(
        "payments",
        sa.Column("receipt_total", sa.Numeric(precision=20, scale=2), nullable=True),
    )

    op.execute("DROP INDEX one_active_refund")
    op.execute(
        "CREATE UNIQUE INDEX one_active_refund ON payment_refunds (payment_id) WHERE state NOT IN ('rejected','partial')"
    )
    op.execute(
        "CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON finance_events FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )
    op.execute(
        "CREATE TRIGGER immutable_proof BEFORE UPDATE OF evidence, receipt_total, reference, amount ON payments FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )
    op.execute(
        "CREATE TRIGGER immutable_credit BEFORE UPDATE OF line, units, amount, payment_id ON payment_refunds FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("""DO $$ BEGIN
        IF EXISTS (SELECT 1 FROM finance_events) OR EXISTS (SELECT 1 FROM payment_refunds WHERE amount IS NOT NULL) OR EXISTS (SELECT 1 FROM payments WHERE evidence IS NOT NULL) THEN
            RAISE EXCEPTION '0027 financial history exists. Restore a pre-upgrade backup or fix forward.';
        END IF;
    END $$""")
    op.execute("DROP TRIGGER immutable_credit ON payment_refunds")
    op.execute("DROP TRIGGER immutable_proof ON payments")
    op.execute("DROP INDEX one_active_refund")
    op.execute(
        "CREATE UNIQUE INDEX one_active_refund ON payment_refunds (payment_id) WHERE state <> 'rejected'"
    )
    op.drop_column("payments", "receipt_total")
    op.drop_column("payments", "evidence")
    op.drop_column("payment_refunds", "amount")
    op.drop_column("payment_refunds", "units")
    op.drop_column("payment_refunds", "line")
    op.create_unique_constraint(
        op.f("finance_journals_reversal_of_key"),
        "finance_journals",
        ["reversal_of"],
        postgresql_nulls_not_distinct=False,
    )
    op.drop_index(op.f("ix_finance_events_outlet"), table_name="finance_events")
    op.drop_table("finance_events")
