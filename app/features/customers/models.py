from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Address(Base):
    __tablename__ = "customer_addresses"
    __table_args__ = (UniqueConstraint("owner", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key: Mapped[UUID]
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    recipient: Mapped[str]
    phone: Mapped[str]
    address: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    archived: Mapped[bool] = mapped_column(default=False)


class Saved(Base):
    __tablename__ = "saved_packs"
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    outlet: Mapped[str] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(primary_key=True)


class MemberEvent(Base):
    __tablename__ = "member_events"
    __table_args__ = (
        UniqueConstraint("actor", "key"),
        UniqueConstraint("target", "action", "step"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key: Mapped[UUID]
    outlet: Mapped[str] = mapped_column(index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    action: Mapped[str]
    target: Mapped[UUID | None] = mapped_column(ForeignKey("member_events.id"))
    step: Mapped[int]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Interests(Base):
    __tablename__ = "customer_interests"
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    outlet: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[int]
    history: Mapped[bool]
    alerts: Mapped[bool]
    offers: Mapped[bool]
    recent: Mapped[list[str]] = mapped_column(JSONB)
    watches: Mapped[list[str]] = mapped_column(JSONB)
