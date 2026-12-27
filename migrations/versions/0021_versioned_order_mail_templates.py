"""versioned order mail templates

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-27 08:40:15.186847

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "order_mail_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("key", sa.Uuid(), nullable=False),
        sa.Column("actor", sa.Uuid(), nullable=False),
        sa.Column("grant_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(), nullable=False),
        sa.Column("reason", sa.String(), nullable=False),
        sa.Column("draft_id", sa.Uuid(), nullable=False),
        sa.Column("content", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["actor"],
            ["accounts.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("actor", "key"),
        sa.UniqueConstraint("outlet", "version"),
    )
    op.add_column("order_mail_jobs", sa.Column("template_id", sa.Uuid(), nullable=True))
    op.execute(
        "CREATE TRIGGER immutable_order_template BEFORE UPDATE OR DELETE ON order_mail_templates FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )
    op.create_foreign_key(
        "fk_mail_template",
        "order_mail_jobs",
        "order_mail_templates",
        ["template_id"],
        ["id"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint("fk_mail_template", "order_mail_jobs", type_="foreignkey")
    op.drop_column("order_mail_jobs", "template_id")
    op.drop_table("order_mail_templates")
