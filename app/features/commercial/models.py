from datetime import datetime
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class CommercialLog(Base):
    __tablename__ = "commercial_events"
    __table_args__ = (
        UniqueConstraint("outlet", "decision", "version"),
        UniqueConstraint("actor", "key"),
        CheckConstraint("version>0"),
        CheckConstraint(
            "action IN ('draft','submit','approve','reject','apply','restore','withdraw','freeze')"
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    outlet: Mapped[str]
    decision: Mapped[str]
    version: Mapped[int]
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    grant_id: Mapped[UUID]
    key: Mapped[UUID]
    action: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revision: Mapped[UUID]
    source: Mapped[UUID | None] = mapped_column(ForeignKey("commercial_events.id"))
    reason: Mapped[str]
    evidence: Mapped[str | None]
    plan: Mapped[dict[str, Any]] = mapped_column(JSONB)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    calculation: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
