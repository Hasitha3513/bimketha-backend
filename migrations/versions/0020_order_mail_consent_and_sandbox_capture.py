"""order mail consent and sandbox capture

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-27 08:25:54.660680

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "order_mail_preferences",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("owner", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("locale", sa.String(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["owner"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner", "key"),
        sa.UniqueConstraint("owner", "outlet", "version"),
    )
    op.create_table(
        "order_mail_jobs",
        sa.Column("event", sa.Uuid(), nullable=False),
        sa.Column("preference", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("due", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "attempts BETWEEN 0 AND 3 AND status IN ('queued','captured','failed','cancelled')"
        ),
        sa.ForeignKeyConstraint(
            ["event"],
            ["order_outbox.id"],
        ),
        sa.ForeignKeyConstraint(
            ["preference"],
            ["order_mail_preferences.id"],
        ),
        sa.PrimaryKeyConstraint("event"),
    )
    op.create_index(
        op.f("ix_order_mail_jobs_due"), "order_mail_jobs", ["due"], unique=False
    )
    op.create_table(
        "order_mail_attempts",
        sa.Column("event", sa.Uuid(), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("outcome", sa.String(), nullable=False),
        sa.Column("message", sa.String(), nullable=True),
        sa.ForeignKeyConstraint(
            ["event"],
            ["order_mail_jobs.event"],
        ),
        sa.PrimaryKeyConstraint("event", "number"),
    )
    for table in ("order_mail_preferences", "order_mail_attempts"):
        op.execute(
            f"CREATE TRIGGER immutable_{table} BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_table("order_mail_attempts")
    op.drop_index(op.f("ix_order_mail_jobs_due"), table_name="order_mail_jobs")
    op.drop_table("order_mail_jobs")
    op.drop_table("order_mail_preferences")
