"""single use buyer handoffs

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-27 01:25:41.226716

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("order_attributions", sa.Column("assist", sa.Uuid(), nullable=True))
    op.create_unique_constraint("uq_order_assist", "order_attributions", ["assist"])
    op.create_foreign_key(
        "fk_order_assist", "order_attributions", "partner_requests", ["assist"], ["id"]
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_order_assist", "order_attributions", type_="foreignkey")
    op.drop_constraint("uq_order_assist", "order_attributions", type_="unique")
    op.drop_column("order_attributions", "assist")
