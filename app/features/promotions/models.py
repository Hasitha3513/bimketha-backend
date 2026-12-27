from datetime import date
from decimal import Decimal
from uuid import UUID

from sqlalchemy import CheckConstraint, ForeignKey, Numeric
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Campaign(Base):
    __tablename__ = "coupon_campaigns"
    __table_args__ = (CheckConstraint("starts<=ends AND discount>0 AND minimum>=0"),)
    outlet: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(primary_key=True)
    category: Mapped[str]
    product: Mapped[str | None]
    starts: Mapped[date]
    ends: Mapped[date]
    consent: Mapped[bool]
    active: Mapped[bool]
    minimum: Mapped[Decimal] = mapped_column(Numeric(16, 2))
    discount: Mapped[Decimal] = mapped_column(Numeric(16, 2))


class Access(Base):
    __tablename__ = "coupon_access"
    outlet: Mapped[str] = mapped_column(primary_key=True)
    member: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    enabled: Mapped[bool]
    version: Mapped[int]


class Redemption(Base):
    __tablename__ = "coupon_redemptions"
    outlet: Mapped[str] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(primary_key=True)
    member: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("customer_orders.id"), unique=True
    )
