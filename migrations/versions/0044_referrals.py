"""D13 referral clearance queue."""

import sqlalchemy as sa
from alembic import op

revision = "0044"
down_revision = "0043"


def upgrade() -> None:
    op.create_table(
        "referral_claims",
        sa.Column("source", sa.Uuid, primary_key=True),
        sa.Column("outlet", sa.String, nullable=False, index=True),
        sa.Column("buyer", sa.Uuid, sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column(
            "partner", sa.Uuid, sa.ForeignKey("partner_agreements.id"), nullable=False
        ),
        sa.Column(
            "policy", sa.Uuid, sa.ForeignKey("policy_revisions.id"), nullable=False
        ),
        sa.Column("payout", sa.Uuid, sa.ForeignKey("policy_revisions.id")),
        sa.Column("channel", sa.String, nullable=False),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("basis", sa.Numeric(20, 2), nullable=False),
        sa.Column("due", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String, nullable=False),
        sa.Column("maker", sa.Uuid),
        sa.Column("reviewer", sa.Uuid),
        sa.UniqueConstraint("outlet", "buyer"),
    )


def downgrade() -> None:
    op.execute("LOCK TABLE referral_claims,policy_revisions IN ACCESS EXCLUSIVE MODE")
    op.execute(
        """DO $$ BEGIN IF EXISTS(SELECT FROM referral_claims) OR EXISTS(SELECT FROM policy_revisions WHERE key='d13:referral') THEN RAISE EXCEPTION 'Keep referral history'; END IF; END $$"""
    )
    op.drop_table("referral_claims")
