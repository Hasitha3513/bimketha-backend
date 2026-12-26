from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey, Numeric, UniqueConstraint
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
