"""release_indexes

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-27 05:37:00.099830

"""

from collections.abc import Sequence

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0014"
down_revision: str | Sequence[str] | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_index(
        "ix_outlet_audit_time", "audit_events", ["outlet", "at"], unique=False
    )
    op.create_index(
        "ix_engagement_library",
        "engagement_entries",
        ["outlet", "state", "created"],
        unique=False,
    )
    op.create_index(
        "ix_engagement_personal",
        "engagement_entries",
        ["outlet", "owner", "created"],
        unique=False,
    )
    op.create_index(
        "ix_workspace_queue",
        "workspace_records",
        ["outlet", "code", "due", "id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_workspace_queue", table_name="workspace_records")
    op.drop_index("ix_engagement_personal", table_name="engagement_entries")
    op.drop_index("ix_engagement_library", table_name="engagement_entries")
    op.drop_index("ix_outlet_audit_time", table_name="audit_events")
