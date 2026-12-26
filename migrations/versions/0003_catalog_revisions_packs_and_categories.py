"""Catalog revisions packs and categories

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-26 23:20:37.379037

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "catalog_categories",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("name", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("outlet", "slug"),
        sa.UniqueConstraint("id"),
    )
    op.create_table(
        "catalog_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("draft", sa.Uuid(), nullable=False),
        sa.Column("published", sa.Uuid(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "id"),
        sa.UniqueConstraint("outlet", "slug"),
    )
    op.create_table(
        "catalog_revisions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("category", sa.String(), nullable=False),
        sa.Column("name", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "description", postgresql.JSONB(astext_type=sa.Text()), nullable=False
        ),
        sa.Column("media", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("starts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends", sa.DateTime(timezone=True), nullable=True),
        sa.Column("search_text", sa.String(), nullable=False),
        sa.ForeignKeyConstraint(
            ["outlet", "category"],
            ["catalog_categories.outlet", "catalog_categories.slug"],
        ),
        sa.ForeignKeyConstraint(
            ["outlet", "product"],
            ["catalog_products.outlet", "catalog_products.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product", "version"),
        sa.UniqueConstraint("product", "id"),
    )
    op.create_table(
        "catalog_packs",
        sa.Column("revision", sa.Uuid(), nullable=False),
        sa.Column("sku", sa.String(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("size", sa.Integer(), nullable=False),
        sa.Column("unit", sa.String(), nullable=False),
        sa.Column("price", sa.Numeric(precision=12, scale=0), nullable=False),
        sa.Column("offers", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.CheckConstraint("price > 0"),
        sa.ForeignKeyConstraint(
            ["revision"],
            ["catalog_revisions.id"],
        ),
        sa.PrimaryKeyConstraint("revision", "sku"),
        sa.UniqueConstraint("revision", "position"),
    )
    # Products reference only their own revisions. Draft creation inserts both
    # rows in one transaction, so validate the pointers at commit.
    for pointer in ("draft", "published"):
        op.create_foreign_key(
            "fk_product_" + pointer,
            "catalog_products",
            "catalog_revisions",
            ["id", pointer],
            ["product", "id"],
            deferrable=True,
            initially="DEFERRED",
        )


def downgrade() -> None:
    """Downgrade schema."""
    for pointer in ("draft", "published"):
        op.drop_constraint(
            "fk_product_" + pointer, "catalog_products", type_="foreignkey"
        )
    op.drop_table("catalog_packs")
    op.drop_table("catalog_revisions")
    op.drop_table("catalog_products")
    op.drop_table("catalog_categories")
