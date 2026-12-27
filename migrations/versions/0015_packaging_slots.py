"""packaging_slots

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-27 05:42:47.834918

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "packaging_slots",
        sa.Column("batch", sa.Uuid(), nullable=False),
        sa.Column("worker", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("machine", sa.String(), nullable=False),
        sa.Column("start_minute", sa.Integer(), nullable=False),
        sa.Column("end_minute", sa.Integer(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "start_minute>=0 AND start_minute<end_minute AND end_minute<=1440 AND version>0"
        ),
        sa.ForeignKeyConstraint(
            ["batch"],
            ["packaging_batches.id"],
        ),
        sa.ForeignKeyConstraint(
            ["worker"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("batch"),
    )
    op.create_index(
        op.f("ix_packaging_slots_day"), "packaging_slots", ["day"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_packaging_slots_day"), table_name="packaging_slots")
    op.drop_table("packaging_slots")
