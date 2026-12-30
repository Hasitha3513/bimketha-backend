"""Optional staff boundaries. Existing roles retain their grants."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0034"
down_revision = "0033"


def upgrade() -> None:
    op.add_column(
        "outlet_grants",
        sa.Column("boundaries", JSONB(), nullable=False, server_default="{}"),
    )


def downgrade() -> None:
    op.execute("LOCK TABLE outlet_grants, policy_revisions IN ACCESS EXCLUSIVE MODE")
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM outlet_grants WHERE boundaries <> '{}'::jsonb)
        OR EXISTS (SELECT FROM policy_revisions WHERE key LIKE 'd10:%')
        THEN RAISE EXCEPTION 'Preserve D10 boundaries before rollback'; END IF; END $$""")
    op.drop_column("outlet_grants", "boundaries")
