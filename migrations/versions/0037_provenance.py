"""D07. Preserve supplier evidence and the exact reviewed claims with the packing run."""

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import JSONB

revision = "0037"
down_revision = "0036"


def upgrade() -> None:
    from alembic import op

    op.add_column("packaging_batches", sa.Column("provenance", JSONB(), nullable=True))


def downgrade() -> None:
    from alembic import op

    op.execute(
        "LOCK TABLE policy_revisions, packaging_batches IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM policy_revisions WHERE key='d07:provenance')
    OR EXISTS(SELECT FROM packaging_batches WHERE provenance IS NOT NULL)
    THEN RAISE EXCEPTION 'Keep D07 evidence'; END IF; END $$""")
    op.drop_column("packaging_batches", "provenance")
