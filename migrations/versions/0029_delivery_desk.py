"""delivery_desk

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-27 13:52:39.279652

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | Sequence[str] | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_constraint("customer_orders_state_check", "customer_orders", type_="check")
    op.create_check_constraint(
        "customer_orders_state_check",
        "customer_orders",
        "state IN ('pending','cancelled','expired','paid','refunded','cod')",
    )
    op.add_column(
        "delivery_options", sa.Column("capacity", sa.Integer(), nullable=True)
    )
    op.add_column("delivery_options", sa.Column("location", sa.String(), nullable=True))
    op.add_column("order_fulfillments", sa.Column("zone", sa.String(), nullable=True))
    op.add_column("order_fulfillments", sa.Column("driver", sa.Uuid(), nullable=True))
    op.add_column(
        "order_fulfillments", sa.Column("collector", sa.Uuid(), nullable=True)
    )
    op.add_column(
        "order_fulfillments", sa.Column("settlement", sa.Uuid(), nullable=True)
    )
    op.create_foreign_key(None, "order_fulfillments", "accounts", ["driver"], ["id"])
    op.create_foreign_key(
        None, "order_fulfillments", "pos_shifts", ["settlement"], ["id"]
    )
    op.create_foreign_key(None, "order_fulfillments", "accounts", ["collector"], ["id"])

    op.execute(
        """UPDATE order_fulfillments AS s SET driver=(SELECT actor FROM fulfillment_steps WHERE order_id=s.order_id AND action='assign' ORDER BY version DESC LIMIT 1) WHERE s.courier IS NOT NULL"""
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        """DO $$ BEGIN IF EXISTS (SELECT 1 FROM payments WHERE method='cod') OR EXISTS (SELECT 1 FROM delivery_options WHERE kind='zone' OR capacity IS NOT NULL OR location IS NOT NULL) OR EXISTS (SELECT 1 FROM fulfillment_steps WHERE data->>'driver' IS NOT NULL OR action='uncollected') OR EXISTS (SELECT 1 FROM outlet_grants WHERE role='driver') THEN RAISE EXCEPTION 'Preserve delivery history and restore a verified backup or fix forward'; END IF; END $$"""
    )
    op.drop_constraint("customer_orders_state_check", "customer_orders", type_="check")
    op.create_check_constraint(
        "customer_orders_state_check",
        "customer_orders",
        "state IN ('pending','cancelled','expired','paid','refunded')",
    )
    op.drop_column("order_fulfillments", "settlement")
    op.drop_column("order_fulfillments", "collector")
    op.drop_column("order_fulfillments", "driver")
    op.drop_column("order_fulfillments", "zone")
    op.drop_column("delivery_options", "location")
    op.drop_column("delivery_options", "capacity")
