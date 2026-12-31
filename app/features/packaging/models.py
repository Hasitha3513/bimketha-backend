from datetime import date
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Batch(Base):
    __tablename__ = "packaging_batches"
    __table_args__ = (
        CheckConstraint("units > 0 AND rejects >= 0 AND waste >= 0 AND size_g > 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    source: Mapped[UUID] = mapped_column(ForeignKey("purchase_orders.id"), index=True)
    maker: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    code: Mapped[str] = mapped_column(unique=True)
    sku: Mapped[str]
    size_g: Mapped[int]
    units: Mapped[int]
    rejects: Mapped[int]
    waste: Mapped[int]
    expiry: Mapped[date]
    state: Mapped[str] = mapped_column(default="reserved")
    held: Mapped[bool] = mapped_column(default=False)
    recalled: Mapped[bool] = mapped_column(default=False)

    provenance: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))

    @property
    def used_g(self) -> int:
        return self.size_g * (self.units + self.rejects) + self.waste


class Slot(Base):
    __tablename__ = "packaging_slots"
    __table_args__ = (
        CheckConstraint(
            "start_minute>=0 AND start_minute<end_minute AND end_minute<=1440 AND version>0"
        ),
    )
    batch: Mapped[UUID] = mapped_column(
        ForeignKey("packaging_batches.id"), primary_key=True
    )
    worker: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    day: Mapped[date] = mapped_column(index=True)
    machine: Mapped[str]
    start_minute: Mapped[int]
    end_minute: Mapped[int]
    version: Mapped[int]
