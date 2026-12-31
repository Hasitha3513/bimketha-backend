"""D02 royalty control events and delivery-time earning terms."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0041"
down_revision = "0040"


def upgrade() -> None:
    op.add_column(
        "partner_ledger",
        sa.Column("royalty_policy", sa.Uuid(), sa.ForeignKey("policy_revisions.id")),
    )
    op.create_table(
        "royalty_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("outlet", sa.String(), nullable=False, index=True),
        sa.Column(
            "owner", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False, index=True
        ),
        sa.Column("actor", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column(
            "policy", sa.Uuid(), sa.ForeignKey("policy_revisions.id"), nullable=False
        ),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("slot", sa.String()),
        sa.Column("target", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("details", JSONB(), nullable=False),
        sa.Column("command", JSONB(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("actor", "key"),
        sa.UniqueConstraint("outlet", "slot"),
    )
    op.execute(
        "CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON royalty_events FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )


def downgrade() -> None:
    op.execute(
        "LOCK TABLE policy_revisions, royalty_events,partner_ledger IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM policy_revisions WHERE key='d02:royalty')
    OR EXISTS(SELECT FROM royalty_events) OR EXISTS(SELECT FROM partner_ledger WHERE royalty_policy IS NOT NULL)
    THEN RAISE EXCEPTION 'Keep royalty history'; END IF; END $$""")
    op.drop_table("royalty_events")
    op.drop_column("partner_ledger", "royalty_policy")
