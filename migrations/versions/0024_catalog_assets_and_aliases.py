"""catalog assets and aliases

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-27 10:52:24.839541

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0024"
down_revision: str | Sequence[str] | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "catalog_assets",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "digest"),
    )
    op.create_table(
        "catalog_aliases",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("slug", sa.String(), nullable=False),
        sa.Column("product", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(
            ["outlet", "product"],
            ["catalog_products.outlet", "catalog_products.id"],
        ),
        sa.PrimaryKeyConstraint("outlet", "slug"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("catalog_aliases")
    op.drop_table("catalog_assets")
