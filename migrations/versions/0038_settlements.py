"""Append-only cash reconciliation and dispute decisions."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0038"
down_revision = "0037"


def upgrade() -> None:
    op.create_table(
        "settlement_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("outlet", sa.String(), nullable=False, index=True),
        sa.Column("actor", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column(
            "policy", sa.Uuid(), sa.ForeignKey("policy_revisions.id"), nullable=False
        ),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("slot", sa.String(), nullable=False),
        sa.Column("target", sa.Uuid(), sa.ForeignKey("partner_requests.id")),
        sa.Column("command", JSONB(), nullable=False),
        sa.Column("details", JSONB(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("actor", "key"),
        sa.UniqueConstraint("outlet", "slot"),
    )
    op.execute(
        "CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON settlement_events FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )


def downgrade() -> None:
    op.execute(
        "LOCK TABLE policy_revisions, settlement_events IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM policy_revisions WHERE key='d05:settlement')
    OR EXISTS(SELECT FROM settlement_events)
    THEN RAISE EXCEPTION 'Keep settlement history'; END IF; END $$""")
    op.drop_table("settlement_events")
