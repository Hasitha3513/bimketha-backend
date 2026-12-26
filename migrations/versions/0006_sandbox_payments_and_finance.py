"""Sandbox payments and finance

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-26 23:54:20.612756

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0006"
down_revision: str | Sequence[str] | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""

    op.drop_constraint("customer_orders_state_check", "customer_orders", type_="check")
    op.create_check_constraint(
        "customer_orders_state_check",
        "customer_orders",
        "state IN ('pending','cancelled','expired','paid','refunded')",
    )
    op.create_table(
        "cash_reconciliations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("expected", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("counted", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("actor", "key"),
    )
    op.create_index(
        op.f("ix_cash_reconciliations_outlet"),
        "cash_reconciliations",
        ["outlet"],
        unique=False,
    )
    op.create_table(
        "finance_discrepancies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("reference", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("resolved", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("note", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reference"),
    )
    op.create_index(
        op.f("ix_finance_discrepancies_outlet"),
        "finance_discrepancies",
        ["outlet"],
        unique=False,
    )
    op.create_table(
        "payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("method", sa.String(), nullable=False),
        sa.Column("reference", sa.String(), nullable=True),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount>0"),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["customer_orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["owner"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "reference"),
        sa.UniqueConstraint("owner", "key"),
    )
    op.create_index(op.f("ix_payments_outlet"), "payments", ["outlet"], unique=False)
    op.create_index(
        "one_active_payment",
        "payments",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("state IN ('pending','approved','paid','refunded')"),
    )
    op.create_table(
        "finance_journals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("reversal_of", sa.Uuid(), nullable=True),
        sa.Column("debit", sa.String(), nullable=False),
        sa.Column("credit", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("posted", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0 AND debit <> credit"),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reversal_of"],
            ["finance_journals.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("payment_id", "kind"),
        sa.UniqueConstraint("reversal_of"),
    )
    op.create_index(
        op.f("ix_finance_journals_outlet"), "finance_journals", ["outlet"], unique=False
    )
    op.create_table(
        "invoice_snapshots",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("issued", sa.DateTime(timezone=True), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["customer_orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("order_id"),
        sa.UniqueConstraint("payment_id"),
    )
    op.create_table(
        "payment_refunds",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner", "key"),
    )
    op.create_index(
        "one_active_refund",
        "payment_refunds",
        ["payment_id"],
        unique=True,
        postgresql_where=sa.text("state <> 'rejected'"),
    )
    op.create_table(
        "sandbox_callbacks",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("payment_id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("currency", sa.String(), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("result", sa.String(), nullable=False),
        sa.Column("received", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["payment_id"],
            ["payments.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )

    op.execute("""
        CREATE FUNCTION prevent_posted_finance_edit() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
          RAISE EXCEPTION 'Posted finance records are immutable';
        END;
        $$
    """)
    for table in ("finance_journals", "invoice_snapshots", "sandbox_callbacks"):
        op.execute(
            f"CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
        )


def downgrade() -> None:
    """Downgrade schema."""

    op.drop_constraint("customer_orders_state_check", "customer_orders", type_="check")
    op.create_check_constraint(
        "customer_orders_state_check",
        "customer_orders",
        "state IN ('pending','cancelled','expired')",
    )
    op.drop_table("sandbox_callbacks")
    op.drop_index(
        "one_active_refund",
        table_name="payment_refunds",
        postgresql_where=sa.text("state <> 'rejected'"),
    )
    op.drop_table("payment_refunds")
    op.drop_table("invoice_snapshots")
    op.drop_index(op.f("ix_finance_journals_outlet"), table_name="finance_journals")
    op.drop_table("finance_journals")
    op.drop_index(
        "one_active_payment",
        table_name="payments",
        postgresql_where=sa.text("state IN ('pending','approved','paid','refunded')"),
    )
    op.drop_index(op.f("ix_payments_outlet"), table_name="payments")
    op.drop_table("payments")
    op.drop_index(
        op.f("ix_finance_discrepancies_outlet"), table_name="finance_discrepancies"
    )
    op.drop_table("finance_discrepancies")
    op.drop_index(
        op.f("ix_cash_reconciliations_outlet"), table_name="cash_reconciliations"
    )
    op.drop_table("cash_reconciliations")
    op.execute("DROP FUNCTION prevent_posted_finance_edit()")
