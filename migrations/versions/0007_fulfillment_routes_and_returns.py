"""fulfillment routes and returns

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-27 00:11:26.465293

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "delivery_options",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("rate", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("rate >= 0 AND version > 0"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "kind", "code"),
    )
    op.create_table(
        "order_fulfillments",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("desk", sa.String(), nullable=True),
        sa.Column("site", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("courier", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("tracking", sa.String(), nullable=True),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("inspector", sa.Uuid(), nullable=True),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("restock", sa.Boolean(), nullable=True),
        sa.CheckConstraint("version >= 0"),
        sa.ForeignKeyConstraint(
            ["inspector"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["customer_orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("order_id"),
    )
    op.create_index(
        op.f("ix_order_fulfillments_desk"), "order_fulfillments", ["desk"], unique=False
    )
    op.create_index(
        op.f("ix_order_fulfillments_outlet"),
        "order_fulfillments",
        ["outlet"],
        unique=False,
    )
    op.create_table(
        "fulfillment_steps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=True),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("stage", sa.String(), nullable=False),
        sa.Column("data", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["order_fulfillments.order_id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("actor", "key"),
        sa.UniqueConstraint("order_id", "version"),
    )

    op.execute("""
        INSERT INTO order_fulfillments(order_id,outlet,desk,stage,version)
        SELECT o.id,q.outlet,
               CASE WHEN q.address IS NULL OR q.address = 'null'::jsonb THEN q.outlet END,
               'queued',0
        FROM customer_orders o JOIN checkout_quotes q ON q.id=o.quote_id
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("fulfillment_steps")
    op.drop_index(op.f("ix_order_fulfillments_outlet"), table_name="order_fulfillments")
    op.drop_index(op.f("ix_order_fulfillments_desk"), table_name="order_fulfillments")
    op.drop_table("order_fulfillments")
    op.drop_table("delivery_options")
