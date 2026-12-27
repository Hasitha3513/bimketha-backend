"""Index approved quotation delivery by recipient and outlet."""

import sqlalchemy as sa
from alembic import op

revision = "0031"
down_revision = "0030"


def upgrade() -> None:
    op.add_column("operations_items", sa.Column("recipient", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_quote_recipient", "operations_items", "accounts", ["recipient"], ["id"]
    )
    op.execute("""UPDATE operations_items SET recipient=CAST(details->>'buyer' AS uuid)
        WHERE kind='quote' AND state IN ('addressed','cleared','issued','received')""")
    op.create_index(
        "ix_quote_inbox", "operations_items", ["outlet", "recipient", "state"]
    )


def downgrade() -> None:
    op.drop_index("ix_quote_inbox", table_name="operations_items")
    op.drop_constraint("fk_quote_recipient", "operations_items", type_="foreignkey")
    op.drop_column("operations_items", "recipient")
