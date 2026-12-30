"""Separate exchange journals and immutable member credit events."""

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"


def upgrade() -> None:
    op.add_column(
        "pos_journals",
        sa.Column("exchange", sa.Uuid(), sa.ForeignKey("pos_reviews.id")),
    )
    op.create_unique_constraint(
        "pos_exchange_posting",
        "pos_journals",
        ["receipt", "kind", "tender", "exchange"],
        postgresql_nulls_not_distinct=True,
    )
    op.drop_constraint(
        "pos_journals_receipt_kind_tender_key", "pos_journals", type_="unique"
    )
    op.create_table(
        "pos_credit_events",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("owner", sa.Uuid(), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("outlet", sa.String(), nullable=False),
        sa.Column("kind", sa.String(), nullable=False),
        sa.Column("target", sa.Uuid(), nullable=False),
        sa.Column("amount", sa.Numeric(18, 2), nullable=False),
        sa.Column("at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("outlet", "kind", "target"),
        sa.CheckConstraint(
            "amount>0 AND kind IN ('consent','permit','issue','spend','restore')"
        ),
    )
    op.create_index("pos_wallet", "pos_credit_events", ["outlet", "owner"])
    op.execute(
        "CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON pos_credit_events FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
    )


def downgrade() -> None:
    op.execute(
        "LOCK TABLE pos_credit_events,pos_journals,pos_reviews IN ACCESS EXCLUSIVE MODE"
    )
    op.execute("""DO $$ BEGIN IF EXISTS(SELECT FROM pos_credit_events)
    OR EXISTS(SELECT FROM pos_reviews WHERE kind='exchange')
    OR EXISTS(SELECT FROM pos_journals WHERE exchange IS NOT NULL)
    THEN RAISE EXCEPTION 'Preserve exchange and credit history'; END IF; END $$""")
    op.drop_table("pos_credit_events")
    op.create_unique_constraint(
        "pos_journals_receipt_kind_tender_key",
        "pos_journals",
        ["receipt", "kind", "tender"],
    )
    op.drop_constraint("pos_exchange_posting", "pos_journals", type_="unique")
    op.drop_column("pos_journals", "exchange")
