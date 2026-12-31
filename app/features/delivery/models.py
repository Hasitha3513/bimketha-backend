from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Option(Base):
    capacity: Mapped[int | None]
    location: Mapped[str | None]
    __tablename__ = "delivery_options"
    __table_args__ = (
        UniqueConstraint("outlet", "kind", "code"),
        CheckConstraint("rate >= 0 AND version > 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    kind: Mapped[str]
    code: Mapped[str]
    name: Mapped[str]
    rate: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    enabled: Mapped[bool]
    version: Mapped[int]


class Shipment(Base):
    pickup_policy: Mapped[UUID | None] = mapped_column(
        ForeignKey("policy_revisions.id")
    )
    pickup_deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    pickup_reminder: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True
    )
    pickup_digest: Mapped[str | None]
    pickup_delegate: Mapped[str | None]
    pickup_custodian: Mapped[str | None]
    zone: Mapped[str | None]
    driver: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    collector: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    settlement: Mapped[UUID | None] = mapped_column(ForeignKey("pos_shifts.id"))
    __tablename__ = "order_fulfillments"
    __table_args__ = (CheckConstraint("version >= 0"),)
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("customer_orders.id"), primary_key=True
    )
    outlet: Mapped[str] = mapped_column(index=True)
    desk: Mapped[str | None] = mapped_column(index=True)
    site: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    courier: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    tracking: Mapped[str | None]
    stage: Mapped[str]
    version: Mapped[int]
    inspector: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    restock: Mapped[bool | None]


class Step(Base):
    __tablename__ = "fulfillment_steps"
    __table_args__ = (
        UniqueConstraint("order_id", "version"),
        UniqueConstraint("actor", "key"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("order_fulfillments.order_id"))
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    key: Mapped[UUID]
    outlet: Mapped[str | None]
    action: Mapped[str]
    version: Mapped[int]
    stage: Mapped[str]
    data: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OptionRevision(Base):
    __tablename__ = "delivery_option_revisions"
    __table_args__ = (UniqueConstraint("actor", "key"),)
    option_id: Mapped[UUID] = mapped_column(
        ForeignKey("delivery_options.id"), primary_key=True
    )
    version: Mapped[int] = mapped_column(primary_key=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    key: Mapped[UUID]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
