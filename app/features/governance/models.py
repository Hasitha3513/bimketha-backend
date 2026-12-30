from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Grant(Base):
    boundaries: Mapped[dict[str, object]] = mapped_column(
        JSONB, default=dict, server_default="{}"
    )
    assigned: Mapped[list[str]] = mapped_column(
        JSONB, default=list, server_default="[]"
    )
    __tablename__ = "outlet_grants"
    __table_args__ = (UniqueConstraint("outlet", "account"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    account: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    role: Mapped[str]
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked: Mapped[bool] = mapped_column(default=False)


class Policy(Base):
    __tablename__ = "policy_revisions"
    __table_args__ = (
        UniqueConstraint("outlet", "key", "version"),
        CheckConstraint("author <> approved_by"),
        CheckConstraint("author <> reviewer"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    key: Mapped[str]
    version: Mapped[int]
    content: Mapped[str]
    author: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    reviewer_grant: Mapped[UUID | None]
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    approved_by: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))


class Audit(Base):
    __tablename__ = "audit_events"
    __table_args__ = (Index("ix_outlet_audit_time", "outlet", "at"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str | None] = mapped_column(index=True)
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    action: Mapped[str]
    target: Mapped[UUID]
    reason: Mapped[str]
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
