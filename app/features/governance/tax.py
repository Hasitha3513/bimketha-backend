"""D03. Independently approved outlet tax rules."""

from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from typing import Literal, Self
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.schemas import Label, Slug
from app.features.identity.schemas import Input
from app.features.identity.service import active_account

from .audit import record
from .models import Policy
from .repository import latest
from .roles import admin
from .schemas import Reason

KEY = "d03:tax"


class Rate(Input):
    scope: Literal["all", "category", "product"]
    slug: Slug | None = None
    treatment: Literal["taxable", "zero", "exempt"]
    rate: Decimal = Field(default=Decimal(0), ge=0, le=100, decimal_places=2)
    evidence: Label

    @model_validator(mode="after")
    def verify(self) -> Self:
        if (self.scope == "all") != (self.slug is None) or (
            self.treatment == "taxable"
        ) != (self.rate > 0):
            raise ValueError("Check scope, slug and tax treatment")
        return self


class Rules(Input):
    mode: Literal["disabled", "inclusive", "exclusive"] = "disabled"
    jurisdiction: Label = "Sri Lanka"
    registration: Label | None = None
    verification: Label | None = None
    effective: date | None = None
    rounding: Literal["half_up", "half_even"] = "half_up"
    disclosure: Label = "Sandbox tax breakdown"
    schedule: list[Rate] = Field(default_factory=list, max_length=250)

    @model_validator(mode="after")
    def verify(self) -> Self:
        keys = {(r.scope, r.slug) for r in self.schedule}
        if len(keys) != len(self.schedule):
            raise ValueError("Duplicate scope")
        if self.mode != "disabled" and not (
            self.registration and self.verification and self.effective and self.schedule
        ):
            raise ValueError(
                "Provide registration, accountant review, effective date and rates"
            )
        return self


class Breakdown(BaseModel):
    rounding: str
    revision: UUID
    version: int
    jurisdiction: str
    disclosure: str
    mode: str
    treatment: str
    rate: Decimal
    net: Decimal
    tax: Decimal
    due: Decimal


class Proposal(Reason):
    action: Literal["propose"]
    version: int = Field(ge=0, strict=True)
    rules: Rules


class Approval(Reason):
    action: Literal["approve"]
    revision: UUID


class Revision(BaseModel):
    id: UUID
    version: int
    author: UUID
    approved_by: UUID | None
    proposal: Proposal


class Panel(BaseModel):
    defaults: Rules
    version: int
    pending: Revision | None
    current: Revision | None
    history: list[Revision]


def render(row: Policy) -> Revision:
    return Revision(
        id=row.id,
        version=row.version,
        author=row.author,
        approved_by=row.approved_by,
        proposal=Proposal.model_validate_json(row.content),
    )


def panel(db: Session, actor: UUID, outlet: str) -> Panel:
    admin(db, actor, outlet)
    rows = list(
        db.scalars(
            select(Policy)
            .filter_by(outlet=outlet, key=KEY)
            .order_by(Policy.version.desc())
        )
    )
    approved = [r for r in rows if r.approved_by]
    return Panel(
        current=current(db, outlet),
        defaults=Rules(),
        version=rows[0].version if rows else 0,
        pending=render(rows[0]) if rows and not rows[0].approved_by else None,
        history=[render(p) for p in approved[:10]],
    )


def change(
    db: Session, actor: UUID, outlet: str, data: Proposal | Approval
) -> Revision:
    head = latest(db, outlet, KEY)
    g = admin(db, actor, outlet)
    if isinstance(data, Proposal):
        if g.role != "business_owner":
            raise HTTPException(403)
        if data.version != (head.version if head else 0):
            raise HTTPException(409)
        row = Policy(
            key=KEY,
            outlet=outlet,
            author=actor,
            content=data.model_dump_json(),
            version=data.version + 1,
        )
        db.add(row)
    else:
        if not head or head.approved_by or data.revision != head.id:
            raise HTTPException(409)
        if head.author == actor:
            raise HTTPException(403)
        active_account(db, head.author)
        if admin(db, head.author, outlet).role != "business_owner":
            raise HTTPException(403)
        row = head
        row.approved_by = actor
    from app.features.inventory.commands import lock

    lock(db, "outlet:" + outlet)
    db.flush()
    record(db, actor, "d03." + data.action, row.id, outlet, data.reason)
    return render(row)


def current(db: Session, outlet: str) -> Revision | None:
    today = datetime.now(ZoneInfo("Asia/Colombo")).date()
    for row in db.scalars(
        select(Policy)
        .filter_by(outlet=outlet, key=KEY)
        .where(Policy.approved_by.is_not(None))
        .order_by(Policy.version.desc())
    ):
        rev = render(row)
        start = rev.proposal.rules.effective
        if not start or start <= today:
            return rev
    return None


def active(db: Session, outlet: str) -> Revision | None:
    rev = current(db, outlet)
    return rev if rev and rev.proposal.rules.mode != "disabled" else None


def calculate(rev: Revision, slug: str, category: str, amount: Decimal) -> Breakdown:
    rules = rev.proposal.rules
    schedule = {(r.scope, r.slug): r for r in rules.schedule}
    rate = (
        schedule.get(("product", slug))
        or schedule.get(("category", category))
        or schedule.get(("all", None))
    )
    if not rate:
        raise HTTPException(409, "Missing tax classification")
    included = rules.mode == "inclusive"
    rounding = ROUND_HALF_UP if rules.rounding == "half_up" else ROUND_HALF_EVEN
    tax = (amount * rate.rate / (100 + rate.rate if included else 100)).quantize(
        Decimal(".01"), rounding
    )
    net = amount - tax if included else amount
    return Breakdown(
        rounding=rules.rounding,
        revision=rev.id,
        version=rev.version,
        jurisdiction=rules.jurisdiction,
        disclosure=rules.disclosure,
        mode=rules.mode,
        treatment=rate.treatment,
        rate=rate.rate,
        net=net,
        tax=tax,
        due=net + tax,
    )


class PublicRate(BaseModel):
    scope: str
    slug: str | None
    rate: Decimal
    treatment: str


class Terms(BaseModel):
    version: int
    mode: str
    rounding: str
    schedule: list[PublicRate]


def terms(db: Session, outlet: str) -> Terms | None:
    rev = active(db, outlet)
    if not rev:
        return None
    r = rev.proposal.rules
    return Terms(
        version=rev.version,
        mode=r.mode,
        rounding=r.rounding,
        schedule=[
            PublicRate.model_validate(x, from_attributes=True) for x in r.schedule
        ],
    )
