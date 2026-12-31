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


class Agreement(Base):
    __tablename__ = "partner_agreements"
    __table_args__ = (
        UniqueConstraint("outlet", "owner", "kind"),
        Index(
            "one_franchise_owner",
            "outlet",
            unique=True,
            postgresql_where=text("kind='franchise' AND active"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    kind: Mapped[str]
    active: Mapped[bool]
    version: Mapped[int]
    starts: Mapped[date]
    ends: Mapped[date]
    terms: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Attribution(Base):
    __tablename__ = "order_attributions"
    assist: Mapped[UUID | None] = mapped_column(
        ForeignKey("partner_requests.id"), unique=True
    )
    order_id: Mapped[UUID] = mapped_column(
        ForeignKey("customer_orders.id"), primary_key=True
    )
    partner: Mapped[UUID] = mapped_column(
        ForeignKey("partner_agreements.id"), index=True
    )
    version: Mapped[int]
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    kind: Mapped[str]


class Entry(Base):
    bonus_policy: Mapped[UUID | None] = mapped_column(ForeignKey("policy_revisions.id"))
    royalty_policy: Mapped[UUID | None] = mapped_column(
        ForeignKey("policy_revisions.id")
    )
    payout_policy: Mapped[UUID | None] = mapped_column(
        ForeignKey("policy_revisions.id")
    )
    loyalty_policy: Mapped[UUID | None] = mapped_column(
        ForeignKey("policy_revisions.id")
    )
    origin: Mapped[UUID | None] = mapped_column(ForeignKey("partner_ledger.id"))
    __tablename__ = "partner_ledger"
    __table_args__ = (
        UniqueConstraint("outlet", "source", "kind"),
        CheckConstraint("amount <> 0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    source: Mapped[UUID]
    kind: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    revision: Mapped[int]
    reversal_of: Mapped[UUID | None] = mapped_column(
        ForeignKey("partner_ledger.id"), unique=True
    )
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Proposal(Base):
    __tablename__ = "partner_requests"
    __table_args__ = (CheckConstraint("maker<>reviewer AND owner<>reviewer"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    maker: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    kind: Mapped[str]
    state: Mapped[str]
    parent: Mapped[UUID | None] = mapped_column(ForeignKey("partner_requests.id"))
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    posted: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    due: Mapped[date | None]


class Operation(Base):
    __tablename__ = "partner_operations"
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    key: Mapped[UUID] = mapped_column(primary_key=True)
    outlet: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class SettlementEvent(Base):
    __tablename__ = "settlement_events"
    __table_args__ = (
        UniqueConstraint("actor", "key"),
        UniqueConstraint("outlet", "slot"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    policy: Mapped[UUID] = mapped_column(ForeignKey("policy_revisions.id"))
    key: Mapped[UUID]
    slot: Mapped[str]
    target: Mapped[UUID | None] = mapped_column(ForeignKey("partner_requests.id"))
    command: Mapped[dict[str, Any]] = mapped_column(JSONB)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class PayoutEvent(Base):
    __tablename__ = "payout_events"
    __table_args__ = (
        UniqueConstraint("actor", "key"),
        UniqueConstraint("outlet", "slot"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    policy: Mapped[UUID] = mapped_column(ForeignKey("policy_revisions.id"))
    key: Mapped[UUID]
    slot: Mapped[str | None]
    target: Mapped[UUID]
    action: Mapped[str]
    command: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RoyaltyEvent(Base):
    __tablename__ = "royalty_events"
    __table_args__ = (
        UniqueConstraint("actor", "key"),
        UniqueConstraint("outlet", "slot"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    policy: Mapped[UUID] = mapped_column(ForeignKey("policy_revisions.id"))
    key: Mapped[UUID]
    slot: Mapped[str | None]
    target: Mapped[UUID]
    action: Mapped[str]
    command: Mapped[dict[str, Any]] = mapped_column(JSONB)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class BonusEvent(Base):
    __tablename__ = "bonus_events"
    __table_args__ = (
        UniqueConstraint("actor", "key"),
        UniqueConstraint("outlet", "slot"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    policy: Mapped[UUID] = mapped_column(ForeignKey("policy_revisions.id"))
    key: Mapped[UUID]
    slot: Mapped[str | None]
    target: Mapped[UUID]
    action: Mapped[str]
    command: Mapped[dict[str, Any]] = mapped_column(JSONB)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class ReferralClaim(Base):
    __tablename__ = "referral_claims"
    source: Mapped[UUID] = mapped_column(primary_key=True)
    outlet: Mapped[str] = mapped_column(index=True)
    buyer: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    partner: Mapped[UUID] = mapped_column(ForeignKey("partner_agreements.id"))
    policy: Mapped[UUID] = mapped_column(ForeignKey("policy_revisions.id"))
    payout: Mapped[UUID | None] = mapped_column(ForeignKey("policy_revisions.id"))
    channel: Mapped[str]
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    basis: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    due: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str]
    maker: Mapped[UUID | None]
    reviewer: Mapped[UUID | None]
    __table_args__ = (UniqueConstraint("outlet", "buyer"),)


class CreditNotice(Base):
    """Persistent staff and buyer inbox for trade invoices."""

    __tablename__ = "trade_notices"
    invoice: Mapped[UUID] = mapped_column(
        ForeignKey("partner_requests.id"), primary_key=True
    )
    event: Mapped[str] = mapped_column(primary_key=True)
    day: Mapped[date] = mapped_column(primary_key=True)
    amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
