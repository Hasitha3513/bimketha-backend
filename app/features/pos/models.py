from datetime import date, datetime
from decimal import Decimal
from typing import Any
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
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Register(Base):
    """An empty device identifies the outlet policy."""

    __tablename__ = "pos_registers"
    referrals: Mapped[bool] = mapped_column(server_default=text("false"))
    outlet: Mapped[str] = mapped_column(primary_key=True)
    device: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[str]
    active: Mapped[bool]
    version: Mapped[int]


class Shift(Base):
    __tablename__ = "pos_shifts"
    __table_args__ = (
        Index(
            "pos_open_device",
            "outlet",
            "device",
            unique=True,
            postgresql_where=text("closed IS NULL"),
        ),
        CheckConstraint("opening>=0 AND expected>=0 AND counted>=0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    device: Mapped[str]
    cashier: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    day: Mapped[date]
    opened: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    closed: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    opening: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    expected: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    counted: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    version: Mapped[int]


class Receipt(Base):
    __tablename__ = "pos_receipts"
    agent: Mapped[UUID | None]
    estimate: Mapped[Decimal | None] = mapped_column(Numeric(20, 2))
    __table_args__ = (
        UniqueConstraint("outlet", "device", "client_id"),
        CheckConstraint(
            "total>0 AND cash>=0 AND electronic>=0 AND cash+electronic=total AND change>=0"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    device: Mapped[str]
    client_id: Mapped[UUID]
    shift: Mapped[UUID] = mapped_column(ForeignKey("pos_shifts.id"), index=True)
    cashier: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    offline: Mapped[bool]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    cash: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    electronic: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    change: Mapped[Decimal] = mapped_column(Numeric(18, 2))

    @property
    def method(self) -> str | None:
        value = self.payload.get("method")
        return str(value) if value else None

    @property
    def saving(self) -> Decimal:
        return Decimal(self.payload.get("saving", "0"))

    @property
    def points(self) -> Decimal:
        return Decimal(self.payload.get("points", "0"))


class Review(Base):
    __tablename__ = "pos_reviews"
    __table_args__ = (
        UniqueConstraint("outlet", "device", "client_id"),
        Index(
            "pos_one_reversal",
            "receipt",
            unique=True,
            postgresql_where=text("kind='reverse' AND state <> 'rejected'"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    device: Mapped[str]
    shift: Mapped[UUID] = mapped_column(ForeignKey("pos_shifts.id"))
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    client_id: Mapped[UUID | None]
    receipt: Mapped[UUID | None] = mapped_column(ForeignKey("pos_receipts.id"))
    kind: Mapped[str]
    state: Mapped[str]
    reason: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    estimate: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Action(Base):
    __tablename__ = "pos_actions"
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    key: Mapped[UUID] = mapped_column(primary_key=True)
    outlet: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    target: Mapped[UUID]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class DayClose(Base):
    __tablename__ = "pos_daily_closes"
    outlet: Mapped[str] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    report: Mapped[dict[str, Any]] = mapped_column(JSONB)


class CreditEvent(Base):
    __tablename__ = "pos_credit_events"
    __table_args__ = (
        UniqueConstraint("outlet", "kind", "target"),
        Index("pos_wallet", "outlet", "owner"),
        CheckConstraint(
            "amount>0 AND kind IN ('consent','permit','issue','spend','restore')"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    outlet: Mapped[str]
    kind: Mapped[str]
    target: Mapped[UUID]
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
