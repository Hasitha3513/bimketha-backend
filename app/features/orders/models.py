from datetime import datetime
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


class Quote(Base):
    options: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))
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
    loyalty_policy: Mapped[UUID | None] = mapped_column(
        ForeignKey("policy_revisions.id")
    )
    __tablename__ = "customer_orders"
    __table_args__ = (
        UniqueConstraint("owner", "key"),
        UniqueConstraint("owner", "cancel_key"),
        CheckConstraint(
            "state IN ('pending','cancelled','expired','paid','refunded','cod')"
        ),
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
    __table_args__ = (
        UniqueConstraint("order_id", "state"),
        CheckConstraint(
            "attempts BETWEEN 0 AND 3 AND cycle >= 0", name="notice_bounds"
        ),
        Index(
            "order_notice_due",
            "due",
            "created",
            postgresql_where=text("delivered IS NULL AND attempts < 3"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("customer_orders.id"))
    state: Mapped[str]
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    delivered: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int] = mapped_column(server_default="0")
    cycle: Mapped[int] = mapped_column(server_default="0")
    due: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    failure: Mapped[str | None]
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class NoticeRetry(Base):
    __tablename__ = "order_notice_retries"
    __table_args__ = (UniqueConstraint("event", "cycle"),)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    key: Mapped[UUID] = mapped_column(primary_key=True)
    event: Mapped[UUID] = mapped_column(ForeignKey("order_outbox.id"))
    cycle: Mapped[int]
    reason: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MailPreference(Base):
    __tablename__ = "order_mail_preferences"
    __table_args__ = (
        UniqueConstraint("owner", "outlet", "version"),
        UniqueConstraint("owner", "key"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    outlet: Mapped[str]
    key: Mapped[UUID]
    version: Mapped[int]
    enabled: Mapped[bool]
    locale: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class MailJob(Base):
    template_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("order_mail_templates.id", name="fk_mail_template")
    )
    __tablename__ = "order_mail_jobs"
    __table_args__ = (
        CheckConstraint(
            "attempts BETWEEN 0 AND 3 AND status IN ('queued','captured','failed','cancelled')"
        ),
    )
    event: Mapped[UUID] = mapped_column(ForeignKey("order_outbox.id"), primary_key=True)
    preference: Mapped[UUID] = mapped_column(ForeignKey("order_mail_preferences.id"))
    status: Mapped[str] = mapped_column(default="queued")
    attempts: Mapped[int] = mapped_column(default=0)
    due: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)


class MailAttempt(Base):
    __tablename__ = "order_mail_attempts"
    event: Mapped[UUID] = mapped_column(
        ForeignKey("order_mail_jobs.event"), primary_key=True
    )
    number: Mapped[int] = mapped_column(primary_key=True)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    outcome: Mapped[str]
    message: Mapped[str | None]


class MailTemplateEvent(Base):
    __tablename__ = "order_mail_templates"
    __table_args__ = (
        UniqueConstraint("actor", "key"),
        UniqueConstraint("outlet", "version"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    outlet: Mapped[str]
    version: Mapped[int]
    key: Mapped[UUID]
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    grant_id: Mapped[UUID]
    action: Mapped[str]
    reason: Mapped[str]
    draft_id: Mapped[UUID]
    content: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class OrderReview(Base):
    __tablename__ = "order_reviews"
    __table_args__ = (
        UniqueConstraint("order_id", "version"),
        UniqueConstraint("actor", "key"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    order_id: Mapped[UUID] = mapped_column(ForeignKey("customer_orders.id"))
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    key: Mapped[UUID]
    version: Mapped[int]
    action: Mapped[str]
    reason: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    context: Mapped[str]
