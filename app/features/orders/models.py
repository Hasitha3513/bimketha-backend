from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Quote(Base):
    coupon: Mapped[str | None]
    saving: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    __tablename__ = "checkout_quotes"
    __table_args__ = (UniqueConstraint("owner", "key"), CheckConstraint("total>0"))
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    key: Mapped[UUID]
    outlet: Mapped[str]
    version: Mapped[int]
    locale: Mapped[str]
    address: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    total: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Order(Base):
    __tablename__ = "customer_orders"
    __table_args__ = (
        UniqueConstraint("owner", "key"),
        UniqueConstraint("owner", "cancel_key"),
        CheckConstraint("state IN ('pending','cancelled','expired','paid','refunded')"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    key: Mapped[UUID]
    quote_id: Mapped[UUID] = mapped_column(
        ForeignKey("checkout_quotes.id"), unique=True
    )
    state: Mapped[str]
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    closed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    cancel_key: Mapped[UUID | None]
    reason: Mapped[str | None]


class Event(Base):
    __tablename__ = "order_outbox"
    __table_args__ = (UniqueConstraint("order_id", "state"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("customer_orders.id"))
    state: Mapped[str]
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    delivered: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
