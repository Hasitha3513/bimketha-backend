"""Preserve earning terms and the original ledger line for partial returns."""

import sqlalchemy as sa
from alembic import op

revision = "0036"
down_revision = "0035"


def upgrade() -> None:
    for table in ("partner_ledger", "customer_orders"):
        op.add_column(
            table,
            sa.Column(
                "loyalty_policy", sa.Uuid(), sa.ForeignKey("policy_revisions.id")
            ),
        )
    op.add_column(
        "partner_ledger",
        sa.Column("origin", sa.Uuid(), sa.ForeignKey("partner_ledger.id")),
    )


def downgrade() -> None:
    op.execute(
        "LOCK TABLE policy_revisions, customer_orders, partner_ledger, member_events IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM policy_revisions WHERE key='d09:loyalty')
        OR EXISTS(SELECT FROM partner_ledger WHERE origin IS NOT NULL OR loyalty_policy IS NOT NULL)
        OR EXISTS(SELECT FROM customer_orders WHERE loyalty_policy IS NOT NULL)
        OR EXISTS(SELECT FROM member_events WHERE action='birthday')
        THEN RAISE EXCEPTION 'Preserve loyalty history'; END IF; END $$""")
    op.drop_column("partner_ledger", "origin")
    for table in ("partner_ledger", "customer_orders"):
        op.drop_column(table, "loyalty_policy")
