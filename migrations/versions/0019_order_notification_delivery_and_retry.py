"""order notification delivery and retry

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-27 08:14:38.792348

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0019"
down_revision: str | Sequence[str] | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "order_notice_retries",
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("event", sa.Uuid(), nullable=False),
        sa.Column("cycle", sa.Integer(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["event"],
            ["order_outbox.id"],
        ),
        sa.PrimaryKeyConstraint("actor", "key"),
        sa.UniqueConstraint("event", "cycle"),
    )
    op.add_column(
        "order_outbox",
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "order_outbox",
        sa.Column("cycle", sa.Integer(), server_default="0", nullable=False),
    )
    op.add_column(
        "order_outbox", sa.Column("due", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("order_outbox", sa.Column("failure", sa.String(), nullable=True))
    op.add_column(
        "order_outbox", sa.Column("read_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_check_constraint(
        "notice_bounds", "order_outbox", "attempts BETWEEN 0 AND 3 AND cycle >= 0"
    )
    op.execute(
        "CREATE TRIGGER immutable_notice_retry BEFORE UPDATE OR DELETE ON order_notice_retries FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )
    op.create_index(
        "order_notice_due",
        "order_outbox",
        ["due", "created"],
        unique=False,
        postgresql_where=sa.text("delivered IS NULL AND attempts < 3"),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("notice_bounds", "order_outbox", type_="check")
    op.drop_index(
        "order_notice_due",
        table_name="order_outbox",
        postgresql_where=sa.text("delivered IS NULL AND attempts < 3"),
    )
    op.drop_column("order_outbox", "read_at")
    op.drop_column("order_outbox", "failure")
    op.drop_column("order_outbox", "due")
    op.drop_column("order_outbox", "cycle")
    op.drop_column("order_outbox", "attempts")
    op.drop_table("order_notice_retries")
