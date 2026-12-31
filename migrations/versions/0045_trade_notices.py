"""D14 invoice notices and escalation history."""

import sqlalchemy as sa
from alembic import op

revision = "0045"
down_revision = "0044"


def upgrade() -> None:
    op.create_table(
        "trade_notices",
        sa.Column(
            "invoice", sa.Uuid, sa.ForeignKey("partner_requests.id"), primary_key=True
        ),
        sa.Column("event", sa.String, primary_key=True),
        sa.Column("day", sa.Date, primary_key=True),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.execute(
        "LOCK TABLE trade_notices,policy_revisions,partner_requests IN ACCESS EXCLUSIVE MODE"
    )
    op.execute(
        """DO $$ BEGIN IF EXISTS(SELECT FROM trade_notices) OR EXISTS(SELECT FROM policy_revisions WHERE key='d14:wholesale') OR EXISTS(SELECT FROM partner_requests WHERE kind LIKE 'credit_%') THEN RAISE EXCEPTION 'Keep credit history'; END IF; END $$"""
    )
    op.drop_table("trade_notices")
