"""Supplier lots packaging inventory and allocation ledger

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-26 23:31:29.850826

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0004"
down_revision: str | Sequence[str] | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "packaging_materials",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("pouches", sa.Integer(), nullable=False),
        sa.CheckConstraint("pouches >= 0"),
        sa.PrimaryKeyConstraint("outlet"),
    )
    op.create_table(
        "storage_bins",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("outlet", "code"),
    )
    op.create_table(
        "suppliers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("normalized", sa.String(), nullable=False),
        sa.Column("contact", sa.String(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "normalized"),
    )
    op.create_table(
        "purchase_orders",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("reference", sa.String(), nullable=False),
        sa.Column("supplier", sa.Uuid(), nullable=False),
        sa.Column("product", sa.Uuid(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("grams", sa.Integer(), nullable=False),
        sa.Column("cost", sa.Numeric(precision=14, scale=2), nullable=False),
        sa.Column("remaining", sa.Integer(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("code", sa.String(), nullable=True),
        sa.Column("bin", sa.String(), nullable=True),
        sa.Column("expiry", sa.Date(), nullable=True),
        sa.Column("received_by", sa.Uuid(), nullable=True),
        sa.Column("recalled", sa.Boolean(), nullable=False),
        sa.CheckConstraint("grams>0 AND remaining BETWEEN 0 AND grams AND cost>0"),
        sa.ForeignKeyConstraint(
            ["product"],
            ["catalog_products.id"],
        ),
        sa.ForeignKeyConstraint(
            ["received_by"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["supplier"],
            ["suppliers.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
        sa.UniqueConstraint("outlet", "reference"),
    )
    op.create_table(
        "supply_operations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("actor", "outlet", "action", "key"),
    )
    op.create_table(
        "packaging_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("source", sa.Uuid(), nullable=False),
        sa.Column("maker", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(), nullable=False),
        sa.Column("sku", sa.String(), nullable=False),
        sa.Column("size_g", sa.Integer(), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("rejects", sa.Integer(), nullable=False),
        sa.Column("waste", sa.Integer(), nullable=False),
        sa.Column("expiry", sa.Date(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("held", sa.Boolean(), nullable=False),
        sa.Column("recalled", sa.Boolean(), nullable=False),
        sa.CheckConstraint("units > 0 AND rejects >= 0 AND waste >= 0 AND size_g > 0"),
        sa.ForeignKeyConstraint(
            ["maker"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["source"],
            ["purchase_orders.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code"),
    )
    op.create_index(
        op.f("ix_packaging_batches_outlet"),
        "packaging_batches",
        ["outlet"],
        unique=False,
    )
    op.create_index(
        op.f("ix_packaging_batches_source"),
        "packaging_batches",
        ["source"],
        unique=False,
    )
    op.create_table(
        "inventory_balances",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("batch", sa.Uuid(), nullable=False),
        sa.Column("product", sa.Uuid(), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("reserved", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("units >= 0 AND reserved BETWEEN 0 AND units"),
        sa.ForeignKeyConstraint(
            ["batch"],
            ["packaging_batches.id"],
        ),
        sa.ForeignKeyConstraint(
            ["product"],
            ["catalog_products.id"],
        ),
        sa.PrimaryKeyConstraint("outlet", "batch"),
    )
    op.create_index(
        op.f("ix_inventory_balances_product"),
        "inventory_balances",
        ["product"],
        unique=False,
    )
    op.create_table(
        "stock_allocations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("batch", sa.Uuid(), nullable=False),
        sa.Column("units", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("destination", sa.String(), nullable=True),
        sa.Column("quote", sa.Numeric(precision=14, scale=2), nullable=True),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=True),
        sa.Column("counted", sa.Integer(), nullable=True),
        sa.Column("expires", sa.DateTime(timezone=True), nullable=True),
        sa.Column("group_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint("units>0"),
        sa.ForeignKeyConstraint(
            ["batch"],
            ["packaging_batches.id"],
        ),
        sa.ForeignKeyConstraint(
            ["owner"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_stock_allocations_destination"),
        "stock_allocations",
        ["destination"],
        unique=False,
    )
    op.create_index(
        op.f("ix_stock_allocations_group_id"),
        "stock_allocations",
        ["group_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_stock_allocations_outlet"),
        "stock_allocations",
        ["outlet"],
        unique=False,
    )
    op.create_table(
        "stock_movements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("batch", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("delta", sa.Integer(), nullable=False),
        sa.Column("reserved_delta", sa.Integer(), nullable=False),
        sa.Column("balance", sa.Integer(), nullable=False),
        sa.Column("reserved", sa.Integer(), nullable=False),
        sa.Column("reference", sa.Uuid(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["batch"],
            ["packaging_batches.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_stock_movements_batch"), "stock_movements", ["batch"], unique=False
    )
    op.create_index(
        op.f("ix_stock_movements_outlet"), "stock_movements", ["outlet"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_stock_movements_outlet"), table_name="stock_movements")
    op.drop_index(op.f("ix_stock_movements_batch"), table_name="stock_movements")
    op.drop_table("stock_movements")
    op.drop_index(op.f("ix_stock_allocations_outlet"), table_name="stock_allocations")
    op.drop_index(op.f("ix_stock_allocations_group_id"), table_name="stock_allocations")
    op.drop_index(
        op.f("ix_stock_allocations_destination"), table_name="stock_allocations"
    )
    op.drop_table("stock_allocations")
    op.drop_index(
        op.f("ix_inventory_balances_product"), table_name="inventory_balances"
    )
    op.drop_table("inventory_balances")
    op.drop_index(op.f("ix_packaging_batches_source"), table_name="packaging_batches")
    op.drop_index(op.f("ix_packaging_batches_outlet"), table_name="packaging_batches")
    op.drop_table("packaging_batches")
    op.drop_table("supply_operations")
    op.drop_table("purchase_orders")
    op.drop_table("suppliers")
    op.drop_table("storage_bins")
    op.drop_table("packaging_materials")
