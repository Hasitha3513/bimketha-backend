from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Entry(Base):
    __tablename__ = "engagement_entries"
    __table_args__ = (
        UniqueConstraint("outlet", "kind", "slot"),
        Index("ix_engagement_library", "outlet", "state", "created"),
        Index(
            "ix_engagement_due", "due_at", postgresql_where=text("due_at IS NOT NULL")
        ),
        Index("ix_engagement_personal", "outlet", "owner", "created"),
        CheckConstraint("version>0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    parent: Mapped[UUID | None] = mapped_column(ForeignKey("engagement_entries.id"))
    slot: Mapped[str | None]
    state: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    due_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Event(Base):
    __tablename__ = "engagement_history"
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    key: Mapped[UUID] = mapped_column(primary_key=True)
    outlet: Mapped[str]
    target: Mapped[UUID] = mapped_column(
        ForeignKey("engagement_entries.id"), index=True
    )
    command: Mapped[dict[str, Any]] = mapped_column(JSONB)
    snapshot: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
