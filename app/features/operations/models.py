from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Case(Base):
    __tablename__ = "operation_cases"
    __table_args__ = (
        UniqueConstraint("outlet", "kind", "reference"),
        CheckConstraint("maker<>reviewer AND version>0"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    outlet: Mapped[str] = mapped_column(index=True)
    maker: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    kind: Mapped[str]
    reference: Mapped[str | None]
    amount: Mapped[Decimal | None] = mapped_column(Numeric(16, 2))
    state: Mapped[str]
    version: Mapped[int]
    details: Mapped[dict[str, Any]] = mapped_column(JSONB)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Journal(Base):
    __tablename__ = "operation_journal"
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    key: Mapped[UUID] = mapped_column(primary_key=True)
    outlet: Mapped[str] = mapped_column(index=True)
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
