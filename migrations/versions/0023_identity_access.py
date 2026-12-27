"""identity contacts sessions and review requests

Revision ID: 0023
Revises: 0022
Create Date: 2026-12-27 10:33:35.057398

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0023"
down_revision: str | Sequence[str] | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "identity_cases",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("reference", sa.Uuid(), nullable=False),
        sa.Column("created", sa.DateTime(timezone=True), nullable=False),
        sa.Column("state", sa.String(), nullable=False),
        sa.Column("reviewer", sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(
            ["account"],
            ["accounts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["reviewer"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("reference"),
    )
    op.create_index(
        op.f("ix_identity_cases_account"), "identity_cases", ["account"], unique=False
    )
    op.create_index(
        op.f("ix_identity_cases_outlet"), "identity_cases", ["outlet"], unique=False
    )
    op.create_index(
        "uq_identity_pending",
        "identity_cases",
        ["account", "outlet", "kind"],
        unique=True,
        postgresql_where=sa.text("state = 'pending'"),
    )
    op.create_table(
        "identity_link_challenges",
        sa.Column("account", sa.Uuid(), nullable=False),
        sa.Column("destination", sa.String(), nullable=False),
        sa.Column("digest", sa.String(), nullable=False),
        sa.Column("issued", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(
            ["account"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("account"),
        sa.UniqueConstraint("destination"),
    )
    op.create_table(
        "identity_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("account", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("destination", sa.String(), nullable=False),
        sa.Column("verified", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["account"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account", "kind"),
        sa.UniqueConstraint("destination"),
    )
    op.add_column(
        "browser_sessions",
        sa.Column(
            "id", sa.Uuid(), server_default=sa.text("gen_random_uuid()"), nullable=False
        ),
    )
    op.add_column(
        "browser_sessions",
        sa.Column("device", sa.String(), server_default="Browser", nullable=False),
    )
    op.create_unique_constraint("uq_browser_session_id", "browser_sessions", ["id"])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("uq_browser_session_id", "browser_sessions", type_="unique")
    op.drop_column("browser_sessions", "device")
    op.drop_column("browser_sessions", "id")
    op.drop_table("identity_links")
    op.drop_table("identity_link_challenges")
    op.drop_index(
        "uq_identity_pending",
        table_name="identity_cases",
        postgresql_where=sa.text("state = 'pending'"),
    )
    op.drop_index(op.f("ix_identity_cases_outlet"), table_name="identity_cases")
    op.drop_index(op.f("ix_identity_cases_account"), table_name="identity_cases")
    op.drop_table("identity_cases")
