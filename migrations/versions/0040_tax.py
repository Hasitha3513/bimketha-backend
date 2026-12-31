"""Preserve invoice tax credits on linked refunds."""

import sqlalchemy as sa
from alembic import op

revision = "0040"
down_revision = "0039"


def upgrade() -> None:
    op.add_column("payment_refunds", sa.Column("tax_credit", sa.Numeric(20, 2)))


def downgrade() -> None:
    if op.get_bind().scalar(
        sa.text(
            "SELECT EXISTS (SELECT 1 FROM payment_refunds WHERE tax_credit IS NOT NULL)"
        )
    ):
        raise RuntimeError("Retain recorded tax credits")
    op.drop_column("payment_refunds", "tax_credit")
