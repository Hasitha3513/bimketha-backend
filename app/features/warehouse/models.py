from datetime import date, datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Supplier(Base):
    __tablename__ = "suppliers"
    __table_args__ = (UniqueConstraint("outlet", "normalized"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    name: Mapped[str]
    normalized: Mapped[str]
    contact: Mapped[str]


class Purchase(Base):
    __tablename__ = "purchase_orders"
    __table_args__ = (
        UniqueConstraint("outlet", "reference"),
        CheckConstraint(
            "returned_g>=0 AND returned_g+remaining<=grams", name="valid_bulk_return"
        ),
        CheckConstraint("grams>0 AND remaining BETWEEN 0 AND grams AND cost>0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    reference: Mapped[str]
    supplier: Mapped[UUID] = mapped_column(ForeignKey("suppliers.id"))
    product: Mapped[UUID] = mapped_column(ForeignKey("catalog_products.id"))
    slug: Mapped[str]
    grams: Mapped[int]
    cost: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    returned_g: Mapped[int] = mapped_column(server_default="0")
    remaining: Mapped[int] = mapped_column(default=0)
    state: Mapped[str] = mapped_column(default="ordered")
    code: Mapped[str | None] = mapped_column(unique=True)
    bin: Mapped[str | None]
    expiry: Mapped[date | None]
    received_by: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    recalled: Mapped[bool] = mapped_column(default=False)


class Materials(Base):
    __tablename__ = "packaging_materials"
    __table_args__ = (CheckConstraint("pouches >= 0"),)
    outlet: Mapped[str] = mapped_column(primary_key=True)
    pouches: Mapped[int]


class StorageBin(Base):
    __tablename__ = "storage_bins"
    outlet: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(primary_key=True)
    capacity: Mapped[int]


class SupplyEntry(Base):
    __tablename__ = "supply_entries"
    __table_args__ = (UniqueConstraint("outlet", "slot"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    action: Mapped[str]
    target: Mapped[UUID]
    slot: Mapped[str | None]
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
