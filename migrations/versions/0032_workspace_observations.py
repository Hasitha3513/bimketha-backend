"""Append-only, scoped terminal readings for staff reviews."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0032"
down_revision = "0031"


def upgrade() -> None:
    op.create_table(
        "workspace_observations",
        sa.Column("id", sa.Uuid(), primary_key=True),
        *(
            sa.Column(k, sa.String(), nullable=False)
            for k in ("outlet", "code", "provider", "subject")
        ),
        *(sa.Column(k, sa.Uuid(), nullable=False) for k in ("event", "operation")),
        *(
            sa.Column(k, sa.DateTime(timezone=True), nullable=False)
            for k in ("observed", "received")
        ),
        sa.Column("fields", JSONB(), nullable=False),
        sa.UniqueConstraint(
            "outlet", "code", "operation", name="uq_observed_operation"
        ),
        sa.UniqueConstraint("outlet", "provider", "event", name="uq_observation_event"),
    )
    op.execute("""CREATE FUNCTION immutable_observation() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN RAISE EXCEPTION 'Observations are append-only'; END; $$""")
    op.execute("""CREATE TRIGGER immutable_observation BEFORE UPDATE OR DELETE
        ON workspace_observations FOR EACH ROW EXECUTE FUNCTION immutable_observation()""")


def downgrade() -> None:
    op.execute("""DO $$ BEGIN IF EXISTS (SELECT FROM workspace_observations)
        THEN RAISE EXCEPTION 'Preserve observation history before rollback'; END IF; END $$""")
    op.drop_table("workspace_observations")
    op.execute("DROP FUNCTION immutable_observation()")
