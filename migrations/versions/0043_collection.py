"""Freeze collection controls on new pickup orders."""

import sqlalchemy as sa
from alembic import op

revision = "0043"
down_revision = "0042"
TABLE = "order_fulfillments"


def upgrade() -> None:
    op.add_column(
        TABLE,
        sa.Column("pickup_policy", sa.Uuid(), sa.ForeignKey("policy_revisions.id")),
    )
    for key in ("deadline", "reminder"):
        op.add_column(TABLE, sa.Column("pickup_" + key, sa.DateTime(timezone=True)))
    for key in ("digest", "delegate", "custodian"):
        op.add_column(TABLE, sa.Column("pickup_" + key, sa.String()))
    op.create_index("ix_order_fulfillments_pickup_reminder", TABLE, ["pickup_reminder"])


def downgrade() -> None:
    op.execute(
        "LOCK TABLE policy_revisions,order_fulfillments IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM policy_revisions WHERE key='d12:collection')
    OR EXISTS(SELECT FROM order_fulfillments WHERE pickup_policy IS NOT NULL)
    THEN RAISE EXCEPTION 'Keep collection history'; END IF; END $$""")
    op.drop_index("ix_order_fulfillments_pickup_reminder", table_name=TABLE)
    for key in ("policy", "deadline", "reminder", "digest", "delegate", "custodian"):
        op.drop_column(TABLE, "pickup_" + key)
