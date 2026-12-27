from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Account(Base):
    __tablename__ = "accounts"
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    email: Mapped[str] = mapped_column(unique=True)
    name: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    active: Mapped[bool] = mapped_column(default=True)


class Challenge(Base):
    __tablename__ = "email_challenges"
    email: Mapped[str] = mapped_column(primary_key=True)
    purpose: Mapped[str]
    name: Mapped[str | None]
    digest: Mapped[str]
    issued: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    consumed: Mapped[bool] = mapped_column(default=False)


class BrowserSession(Base):
    __tablename__ = "browser_sessions"
    id: Mapped[UUID] = mapped_column(
        unique=True, server_default=text("gen_random_uuid()")
    )
    device: Mapped[str] = mapped_column(server_default="Browser")
    digest: Mapped[str] = mapped_column(primary_key=True)
    account: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    expires: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class LinkChallenge(Base):
    __tablename__ = "identity_link_challenges"
    account: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    destination: Mapped[str] = mapped_column(unique=True)
    digest: Mapped[str]
    issued: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    attempts: Mapped[int]


class Link(Base):
    __tablename__ = "identity_links"
    __table_args__ = (UniqueConstraint("account", "kind"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    kind: Mapped[str]
    destination: Mapped[str] = mapped_column(unique=True)
    verified: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class IdentityCase(Base):
    __tablename__ = "identity_cases"
    __table_args__ = (
        Index(
            "uq_identity_pending",
            "account",
            "outlet",
            "kind",
            unique=True,
            postgresql_where=text("state = 'pending'"),
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    account: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), index=True)
    outlet: Mapped[str] = mapped_column(index=True)
    kind: Mapped[str]
    reference: Mapped[UUID] = mapped_column(unique=True)
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(default="pending")
    reviewer: Mapped[UUID | None] = mapped_column(ForeignKey("accounts.id"))
