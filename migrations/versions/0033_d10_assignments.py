"""Retain the current outlet role and store optional switchable assignments."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0033"
down_revision = "0032"


def upgrade() -> None:
    op.add_column(
        "outlet_grants",
        sa.Column("assigned", JSONB(), nullable=False, server_default="[]"),
    )


def downgrade() -> None:
    # A rehearsal with no staff may roll back. Never discard any assignments.
    op.execute("LOCK TABLE outlet_grants, policy_revisions IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM outlet_grants)
        OR EXISTS (SELECT FROM policy_revisions WHERE key LIKE 'd10:%')
        THEN RAISE EXCEPTION 'Preserve D10 assignments and revisions before rollback';
        END IF; END $$""")
    op.drop_column("outlet_grants", "assigned")
