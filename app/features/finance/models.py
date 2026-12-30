from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Invoice(Base):
    __tablename__ = "invoice_snapshots"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("customer_orders.id"), unique=True
    )
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payments.id"), unique=True)
    issued: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Journal(Base):
    __tablename__ = "finance_journals"
    __table_args__ = (
        CheckConstraint("amount > 0 AND debit <> credit"),
        UniqueConstraint("payment_id", "kind"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payments.id"))
    kind: Mapped[str]
    reversal_of: Mapped[UUID | None] = mapped_column(ForeignKey("finance_journals.id"))
    debit: Mapped[str]
    credit: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    posted: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Check(Base):
    __tablename__ = "cash_reconciliations"
    __table_args__ = (UniqueConstraint("actor", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    key: Mapped[UUID]
    expected: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    counted: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Case(Base):
    __tablename__ = "finance_discrepancies"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    reference: Mapped[UUID] = mapped_column(unique=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    resolved: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    note: Mapped[str | None]


class TillEntry(Base):
    __tablename__ = "pos_journals"
    __table_args__ = (
        UniqueConstraint(
            "receipt",
            "kind",
            "tender",
            "exchange",
            name="pos_exchange_posting",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("amount>0 AND debit<>credit"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    exchange: Mapped[UUID | None] = mapped_column(ForeignKey("pos_reviews.id"))
    receipt: Mapped[UUID] = mapped_column(ForeignKey("pos_receipts.id"))
    shift: Mapped[UUID] = mapped_column(ForeignKey("pos_shifts.id"), index=True)
    kind: Mapped[str]
    tender: Mapped[str]
    debit: Mapped[str]
    credit: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    reversal_of: Mapped[UUID | None] = mapped_column(
        ForeignKey("pos_journals.id"), unique=True
    )
    posted: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class FinanceEvent(Base):
    __tablename__ = "finance_events"
    __table_args__ = (
        UniqueConstraint("actor", "key"),
        UniqueConstraint("outlet", "slot"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key: Mapped[UUID]
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    outlet: Mapped[str] = mapped_column(index=True)
    slot: Mapped[str | None]
    action: Mapped[str]
    target: Mapped[UUID | None]
    command: Mapped[dict[str, Any]] = mapped_column(JSONB)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
