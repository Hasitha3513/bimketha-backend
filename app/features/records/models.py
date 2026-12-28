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
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class WorkspaceRecord(Base):
    __tablename__ = "workspace_records"
    __table_args__ = (Index("ix_workspace_queue", "outlet", "code", "due", "id"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    code: Mapped[str]
    maker: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    assignee: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    due: Mapped[date]
    evidence: Mapped[str]
    fields: Mapped[dict[str, str]] = mapped_column(JSONB)
    source: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    assessment: Mapped[dict[str, Any]] = mapped_column(JSONB)
    options: Mapped[dict[str, str]] = mapped_column(JSONB)
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    result: Mapped[UUID | None]
    state: Mapped[str] = mapped_column(default="draft")
    version: Mapped[int] = mapped_column(default=1)
    archived_from: Mapped[str | None]


class WorkItem(Base):
    __tablename__ = "operations_items"
    __table_args__ = (
        Index("ix_quote_inbox", "outlet", "recipient", "state"),
        UniqueConstraint("outlet", "kind", "reference"),
        CheckConstraint("amount >= 0 AND remaining BETWEEN 0 AND amount"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    reference: Mapped[str]
    maker: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    recipient: Mapped[UUID | None] = mapped_column(
        ForeignKey("accounts.id", name="fk_quote_recipient")
    )
    parent: Mapped[UUID | None] = mapped_column(ForeignKey("operations_items.id"))
    origin: Mapped[UUID | None] = mapped_column(
        ForeignKey("workspace_records.id"), unique=True
    )
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    state: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    details: Mapped[dict[str, str]] = mapped_column(JSONB)
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)
    remaining: Mapped[Decimal] = mapped_column(Numeric(18, 2), default=0)


class Revision(Base):
    __tablename__ = "workspace_revisions"
    __table_args__ = (UniqueConstraint("target", "version"),)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    key: Mapped[UUID] = mapped_column(primary_key=True)
    target: Mapped[UUID]
    version: Mapped[int]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    command: Mapped[dict[str, Any]] = mapped_column(JSONB)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)


class Observation(Base):
    """A terminal observation, never a payment acknowledgement for settlement."""

    __tablename__ = "workspace_observations"
    __table_args__ = (
        UniqueConstraint("outlet", "code", "operation", name="uq_observed_operation"),
        UniqueConstraint("outlet", "provider", "event", name="uq_observation_event"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    code: Mapped[str]
    provider: Mapped[str]
    event: Mapped[UUID]
    operation: Mapped[UUID]
    subject: Mapped[str]
    observed: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    received: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fields: Mapped[dict[str, str]] = mapped_column(JSONB)
