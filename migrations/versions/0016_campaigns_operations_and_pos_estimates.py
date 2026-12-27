"""campaigns operations and POS estimates

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-27 07:22:03.005258

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0016"
down_revision: str | Sequence[str] | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "coupon_campaigns",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("product", sa.String(), nullable=True),
        sa.Column("starts", sa.Date(), nullable=False),
        sa.Column("ends", sa.Date(), nullable=False),
        sa.Column("consent", sa.Boolean(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("minimum", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.Column("discount", sa.Numeric(precision=16, scale=2), nullable=False),
        sa.CheckConstraint("starts<=ends AND discount>0 AND minimum>=0"),
        sa.PrimaryKeyConstraint("outlet", "code"),
    )
    op.create_table(
        "coupon_access",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("member", sa.Uuid(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["member"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("outlet", "member"),
    )
    op.create_table(
        "operation_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("maker", sa.Uuid(), nullable=False),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("reference", sa.String(), nullable=True),
        sa.Column("amount", sa.Numeric(precision=16, scale=2), nullable=True),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("details", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("maker<>reviewer AND version>0"),
        sa.ForeignKeyConstraint(
            ["maker"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "kind", "reference"),
    )
    op.create_index(
        op.f("ix_operation_cases_outlet"), "operation_cases", ["outlet"], unique=False
    )
    op.create_table(
        "operation_journal",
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
    op.create_index(
        op.f("ix_operation_journal_outlet"),
        "operation_journal",
        ["outlet"],
        unique=False,
    )
    op.create_table(
        "coupon_redemptions",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("member", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["member"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["customer_orders.id"],
        ),
        sa.PrimaryKeyConstraint("outlet", "code", "member"),
        sa.UniqueConstraint("order_id"),
    )
    op.add_column("checkout_quotes", sa.Column("coupon", sa.String(), nullable=True))
    op.add_column(
        "checkout_quotes",
        sa.Column("saving", sa.Numeric(precision=16, scale=2), nullable=True),
    )
    op.add_column("pos_receipts", sa.Column("agent", sa.Uuid(), nullable=True))
    op.add_column(
        "pos_receipts",
        sa.Column("estimate", sa.Numeric(precision=20, scale=2), nullable=True),
    )
    op.add_column(
        "pos_registers",
        sa.Column(
            "referrals", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("pos_registers", "referrals")
    op.drop_column("pos_receipts", "estimate")
    op.drop_column("pos_receipts", "agent")
    op.drop_column("checkout_quotes", "saving")
    op.drop_column("checkout_quotes", "coupon")
    op.drop_table("coupon_redemptions")
    op.drop_index(op.f("ix_operation_journal_outlet"), table_name="operation_journal")
    op.drop_table("operation_journal")
    op.drop_index(op.f("ix_operation_cases_outlet"), table_name="operation_cases")
    op.drop_table("operation_cases")
    op.drop_table("coupon_access")
    op.drop_table("coupon_campaigns")
