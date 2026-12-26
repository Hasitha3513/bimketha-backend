"""partner agreements benefits and trade

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-27 01:21:29.725591

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "partner_agreements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("starts", sa.Date(), nullable=False),
        sa.Column("ends", sa.Date(), nullable=False),
        sa.Column("terms", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "owner", "kind"),
    )
    op.create_index(
        "one_franchise_owner",
        "partner_agreements",
        ["outlet"],
        unique=True,
        postgresql_where=sa.text("kind='franchise' AND active"),
    )
    op.create_table(
        "partner_ledger",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("source", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("reversal_of", sa.Uuid(), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount <> 0"),
        sa.ForeignKeyConstraint(
            ["owner"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reversal_of"],
            ["partner_ledger.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "source", "kind"),
        sa.UniqueConstraint("reversal_of"),
    )
    op.create_index(
        op.f("ix_partner_ledger_owner"), "partner_ledger", ["owner"], unique=False
    )
    op.create_table(
        "partner_operations",
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("actor", "key"),
    )
    op.create_table(
        "partner_requests",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("maker", sa.Uuid(), nullable=False),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("parent", sa.Uuid(), nullable=True),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("snapshot", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("posted", sa.DateTime(timezone=True), nullable=True),
        sa.Column("due", sa.Date(), nullable=True),
        sa.CheckConstraint("maker<>reviewer AND owner<>reviewer"),
        sa.ForeignKeyConstraint(
            ["maker"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["owner"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["parent"],
            ["partner_requests.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_partner_requests_outlet"), "partner_requests", ["outlet"], unique=False
    )
    op.create_table(
        "order_attributions",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("partner", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["customer_orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["partner"],
            ["partner_agreements.id"],
        ),
        sa.PrimaryKeyConstraint("order_id"),
    )
    op.create_index(
        op.f("ix_order_attributions_partner"),
        "order_attributions",
        ["partner"],
        unique=False,
    )

    op.execute("""
        CREATE TRIGGER immutable_partner_snapshot
        BEFORE UPDATE OF id, outlet, maker, owner, kind, parent, amount, snapshot, created
        OR DELETE ON partner_requests
        FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()
    """)
    op.execute("""
        CREATE TRIGGER immutable_partner_decision BEFORE UPDATE ON partner_requests
        FOR EACH ROW WHEN (OLD.state IN ('preview','rejected','used')
            OR (OLD.state = 'posted' AND OLD.kind <> 'assist'))
        EXECUTE FUNCTION prevent_posted_finance_edit()
    """)
    for table in ("partner_operations", "order_attributions", "partner_ledger"):
        op.execute(
            f"CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_order_attributions_partner"), table_name="order_attributions"
    )
    op.drop_table("order_attributions")
    op.drop_index(op.f("ix_partner_requests_outlet"), table_name="partner_requests")
    op.drop_table("partner_requests")
    op.drop_table("partner_operations")
    op.drop_index(op.f("ix_partner_ledger_owner"), table_name="partner_ledger")
    op.drop_table("partner_ledger")
    op.drop_index(
        "one_franchise_owner",
        table_name="partner_agreements",
        postgresql_where=sa.text("kind='franchise' AND active"),
    )
    op.drop_table("partner_agreements")
