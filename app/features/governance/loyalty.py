"""Reviewed outlet loyalty rules. Legacy sales have no policy reference."""

from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StrictBool, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.identity.schemas import Input, Name
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now

from .audit import record
from .models import Policy
from .repository import latest
from .roles import admin
from .schemas import Reason

KEY = "d09:loyalty"


class Rules(Input):
    pos: StrictBool = True
    online: StrictBool = True
    offline: StrictBool = True
    redeem: StrictBool = True
    spend: Decimal = Field(default=Decimal(100), gt=0, le=10000000, decimal_places=2)
    award: int = Field(default=1, ge=1, le=10000, strict=True)
    value: Decimal = Field(default=Decimal(1), gt=0, le=10000, decimal_places=2)
    minimum: int = Field(default=100, ge=1, le=10000000, strict=True)
    percent: int = Field(default=20, ge=1, le=100, strict=True)
    silver: int = Field(default=250, ge=1, le=100000000, strict=True)
    gold: int = Field(default=1000, ge=2, le=100000000, strict=True)
    months: int = Field(default=12, ge=1, le=120, strict=True)
    notice: int = Field(default=30, ge=1, le=365, strict=True)
    birthday: Name | None = None

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.gold <= self.silver or self.notice > self.months * 31:
            raise ValueError("Check tier thresholds and expiry notice")
        return self


class Proposal(Reason):
    action: Literal["propose"]
    version: int = Field(ge=0, strict=True)
    rules: Rules
    announcement: Name
    starts: AwareDatetime | None = None


class Approval(Reason):
    action: Literal["approve"]
    revision: UUID


class Resolve(Reason):
    action: Literal["review_balance"]
    entry: UUID


class Revision(BaseModel):
    id: UUID
    version: int
    author: UUID
    approved_by: UUID | None
    proposal: Proposal


class Public(BaseModel):
    version: int
    rules: Rules
    announcement: str
    starts: datetime | None


class Debt(BaseModel):
    entry: UUID
    member: UUID
    balance: Decimal


class Panel(BaseModel):
    version: int
    defaults: Rules
    pending: Revision | None
    active: Revision | None
    history: list[Revision]
    debts: list[Debt]


def render(row: Policy) -> Revision:
    return Revision(
        id=row.id,
        version=row.version,
        author=row.author,
        approved_by=row.approved_by,
        proposal=Proposal.model_validate_json(row.content),
    )


def public(row: Revision) -> Public:
    p = row.proposal
    return Public(
        version=row.version, rules=p.rules, announcement=p.announcement, starts=p.starts
    )


def policies(db: Session, outlet: str) -> list[Revision]:
    return [
        render(row)
        for row in db.scalars(
            select(Policy)
            .filter_by(outlet=outlet, key=KEY)
            .where(Policy.approved_by.is_not(None))
            .order_by(Policy.version.desc())
        )
    ]


def active(db: Session, outlet: str) -> Revision | None:
    at = now()
    return next(
        (
            v
            for v in policies(db, outlet)
            if not v.proposal.starts or v.proposal.starts <= at
        ),
        None,
    )


def panel(db: Session, actor: UUID, outlet: str) -> Panel:
    from app.features.partners.loyalty import debts

    g = admin(db, actor, outlet)
    row = db.scalar(
        select(Policy).filter_by(outlet=outlet, key=KEY).order_by(Policy.version.desc())
    )
    return Panel(
        version=row.version if row else 0,
        defaults=Rules(),
        pending=render(row) if row and not row.approved_by else None,
        active=active(db, outlet),
        history=policies(db, outlet)[:10],
        debts=debts(db, outlet) if g.role == "business_owner" else [],
    )


def change(
    db: Session, actor: UUID, outlet: str, data: Proposal | Approval | Resolve
) -> Panel:
    from app.features.partners.loyalty import debts

    head = latest(db, outlet, KEY)
    g = admin(db, actor, outlet)
    if isinstance(data, Resolve):
        check(g.role == "business_owner", 403)
        lock(db, "partners:" + outlet)
        check(
            any(v.entry == data.entry and v.member != actor for v in debts(db, outlet))
        )
        target = data.entry
    elif isinstance(data, Proposal):
        check(g.role == "business_owner", 403)
        check(data.version == (head.version if head else 0))
        check(not data.starts or data.starts > now(), 422)
        row = Policy(
            key=KEY,
            outlet=outlet,
            author=actor,
            content=data.model_dump_json(),
            version=data.version + 1,
        )
        db.add(row)
        db.flush()
        target = row.id
    else:
        check(head and not head.approved_by and data.revision == head.id)
        assert head
        check(head.author != actor, 403)
        active_account(db, head.author)
        check(admin(db, head.author, outlet).role == "business_owner", 403)
        starts = render(head).proposal.starts
        check(not starts or starts > now())
        lock(db, "partners:" + outlet)
        head.approved_by = actor
        target = head.id
    record(db, actor, "d09." + data.action, target, outlet, data.reason)
    db.flush()
    return panel(db, actor, outlet)
