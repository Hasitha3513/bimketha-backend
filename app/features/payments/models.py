from datetime import datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Payment(Base):
    __tablename__ = "payments"
    __table_args__ = (
        UniqueConstraint("owner", "key"),
        UniqueConstraint("outlet", "reference"),
        CheckConstraint("amount>0"),
        Index(
            "one_active_payment",
            "order_id",
            unique=True,
            postgresql_where=text("state IN ('pending','approved','paid','refunded')"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    key: Mapped[UUID]
    outlet: Mapped[str] = mapped_column(index=True)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("customer_orders.id"))
    method: Mapped[str]
    evidence: Mapped[str | None]
    receipt_total: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    reference: Mapped[str | None]
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    state: Mapped[str]
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Callback(Base):
    __tablename__ = "sandbox_callbacks"
    id: Mapped[UUID] = mapped_column(primary_key=True)
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payments.id"))
    order_id: Mapped[UUID]
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    currency: Mapped[str]
    outcome: Mapped[str]
    result: Mapped[str]
    received: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Refund(Base):
    __tablename__ = "payment_refunds"
    __table_args__ = (
        UniqueConstraint("owner", "key"),
        Index(
            "one_active_refund",
            "payment_id",
            unique=True,
            postgresql_where=text("state NOT IN ('rejected','partial')"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    payment_id: Mapped[UUID] = mapped_column(ForeignKey("payments.id"))
    key: Mapped[UUID]
    tax_credit: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    line: Mapped[int | None]
    units: Mapped[int | None]
    amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    reason: Mapped[str]
    state: Mapped[str]
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
