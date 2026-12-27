"""Keep recovery evidence, posted vouchers and redemptions immutable."""

from alembic import op

revision = "0017"
down_revision = "0016"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("operation_journal", "coupon_redemptions"):
        op.execute(
            f"CREATE TRIGGER immutable_record BEFORE UPDATE OR DELETE ON {table} FOR EACH ROW EXECUTE FUNCTION prevent_posted_finance_edit()"
        )
    op.execute("""
    CREATE TRIGGER immutable_voucher BEFORE UPDATE OR DELETE ON operation_cases
    FOR EACH ROW WHEN (OLD.kind='voucher' AND OLD.state='posted')
    EXECUTE FUNCTION prevent_posted_finance_edit()
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER immutable_voucher ON operation_cases")
    for table in ("operation_journal", "coupon_redemptions"):
        op.execute(f"DROP TRIGGER immutable_record ON {table}")
