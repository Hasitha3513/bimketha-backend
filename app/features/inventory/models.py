from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Balance(Base):
    __tablename__ = "inventory_balances"
    __table_args__ = (CheckConstraint("units >= 0 AND reserved BETWEEN 0 AND units"),)
    outlet: Mapped[str] = mapped_column(primary_key=True)
    batch: Mapped[UUID] = mapped_column(
        ForeignKey("packaging_batches.id"), primary_key=True
    )
    product: Mapped[UUID] = mapped_column(ForeignKey("catalog_products.id"), index=True)
    units: Mapped[int] = mapped_column(default=0)
    reserved: Mapped[int] = mapped_column(default=0)
    version: Mapped[int] = mapped_column(default=0)


class Allocation(Base):
    __tablename__ = "stock_allocations"
    __table_args__ = (CheckConstraint("units>0"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    batch: Mapped[UUID] = mapped_column(ForeignKey("packaging_batches.id"))
    units: Mapped[int]
    kind: Mapped[str]
    state: Mapped[str]
    destination: Mapped[str | None] = mapped_column(index=True)
    quote: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    version: Mapped[int | None]
    counted: Mapped[int | None]
    expires: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    group_id: Mapped[UUID | None] = mapped_column(index=True)


class Movement(Base):
    __tablename__ = "stock_movements"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    batch: Mapped[UUID] = mapped_column(ForeignKey("packaging_batches.id"), index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    action: Mapped[str]
    delta: Mapped[int]
    reserved_delta: Mapped[int]
    balance: Mapped[int]
    reserved: Mapped[int]
    reference: Mapped[UUID]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Operation(Base):
    __tablename__ = "supply_operations"
    __table_args__ = (UniqueConstraint("actor", "outlet", "action", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    outlet: Mapped[str]
    action: Mapped[str]
    key: Mapped[UUID]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
