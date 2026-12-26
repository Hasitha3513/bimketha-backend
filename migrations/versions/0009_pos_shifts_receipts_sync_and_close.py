"""pos shifts receipts sync and close

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-27 00:22:12.740101

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0009"
down_revision: str | Sequence[str] | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "pos_registers",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("device", sa.String(), nullable=False),
        sa.Column("name", sa.String(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("outlet", "device"),
    )
    op.create_table(
        "pos_actions",
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("target", sa.Uuid(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("result", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("actor", "key"),
    )
    op.create_index(
        op.f("ix_pos_actions_outlet"), "pos_actions", ["outlet"], unique=False
    )
    op.create_table(
        "pos_daily_closes",
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("report", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("outlet", "day"),
    )
    op.create_table(
        "pos_shifts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("device", sa.String(), nullable=False),
        sa.Column("cashier", sa.Uuid(), nullable=False),
        sa.Column("day", sa.Date(), nullable=False),
        sa.Column("opened", sa.DateTime(timezone=True), nullable=False),
        sa.Column("closed", sa.DateTime(timezone=True), nullable=True),
        sa.Column("opening", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("expected", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("counted", sa.Numeric(precision=20, scale=2), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.CheckConstraint("opening>=0 AND expected>=0 AND counted>=0"),
        sa.ForeignKeyConstraint(
            ["cashier"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "pos_open_device",
        "pos_shifts",
        ["outlet", "device"],
        unique=True,
        postgresql_where=sa.text("closed IS NULL"),
    )
    op.create_table(
        "pos_receipts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("device", sa.String(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column("shift", sa.Uuid(), nullable=False),
        sa.Column("cashier", sa.Uuid(), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("offline", sa.Boolean(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("lines", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("cash", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("electronic", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("total", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("change", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.CheckConstraint(
            "total>0 AND cash>=0 AND electronic>=0 AND cash+electronic=total AND change>=0"
        ),
        sa.ForeignKeyConstraint(
            ["cashier"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["shift"],
            ["pos_shifts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "device", "client_id"),
    )
    op.create_index(
        op.f("ix_pos_receipts_shift"), "pos_receipts", ["shift"], unique=False
    )
    op.create_table(
        "pos_journals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("receipt", sa.Uuid(), nullable=False),
        sa.Column("shift", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("tender", sa.String(), nullable=False),
        sa.Column("debit", sa.String(), nullable=False),
        sa.Column("credit", sa.String(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=18, scale=2), nullable=False),
        sa.Column("reversal_of", sa.Uuid(), nullable=True),
        sa.Column("posted", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount>0 AND debit<>credit"),
        sa.ForeignKeyConstraint(
            ["receipt"],
            ["pos_receipts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reversal_of"],
            ["pos_journals.id"],
        ),
        sa.ForeignKeyConstraint(
            ["shift"],
            ["pos_shifts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("receipt", "kind", "tender"),
        sa.UniqueConstraint("reversal_of"),
    )
    op.create_index(
        op.f("ix_pos_journals_shift"), "pos_journals", ["shift"], unique=False
    )
    op.create_table(
        "pos_reviews",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("device", sa.String(), nullable=False),
        sa.Column("shift", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=True),
        sa.Column("receipt", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("estimate", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["receipt"],
            ["pos_receipts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["shift"],
            ["pos_shifts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("outlet", "device", "client_id"),
    )
    op.create_index(
        op.f("ix_pos_reviews_outlet"), "pos_reviews", ["outlet"], unique=False
    )
    op.create_index(
        "pos_one_reversal",
        "pos_reviews",
        ["receipt"],
        unique=True,
        postgresql_where=sa.text("kind='reverse' AND state <> 'rejected'"),
    )

    for table in ("pos_receipts", "pos_journals", "pos_actions", "pos_daily_closes"):
        op.execute(
            f"CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
        )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "pos_one_reversal",
        table_name="pos_reviews",
        postgresql_where=sa.text("kind='reverse' AND state <> 'rejected'"),
    )
    op.drop_index(op.f("ix_pos_reviews_outlet"), table_name="pos_reviews")
    op.drop_table("pos_reviews")
    op.drop_index(op.f("ix_pos_journals_shift"), table_name="pos_journals")
    op.drop_table("pos_journals")
    op.drop_index(op.f("ix_pos_receipts_shift"), table_name="pos_receipts")
    op.drop_table("pos_receipts")
    op.drop_index(
        "pos_open_device",
        table_name="pos_shifts",
        postgresql_where=sa.text("closed IS NULL"),
    )
    op.drop_table("pos_shifts")
    op.drop_table("pos_daily_closes")
    op.drop_index(op.f("ix_pos_actions_outlet"), table_name="pos_actions")
    op.drop_table("pos_actions")
    op.drop_table("pos_registers")
