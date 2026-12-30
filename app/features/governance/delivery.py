"""Reviewed D06 delivery terms per outlet. Never update historical terms in place."""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, Field, StrictBool, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.identity.schemas import Input, Name
from app.features.identity.service import active_account

from .audit import record
from .models import Policy
from .repository import latest
from .roles import admin
from .schemas import Key, Reason

KEY = "d06:delivery"
Price = Annotated[Decimal, Field(ge=0, max_digits=12, decimal_places=2)]
Text = Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]


class Route(Input):
    code: Key
    first: Price
    extra: Price
    earliest: int = Field(ge=1, le=90, strict=True)
    latest: int = Field(ge=1, le=90, strict=True)
    cod: StrictBool = False
    courier: Key | None = None
    province: Name | None = None
    district: Name | None = None
    city: Name | None = None
    postal: Annotated[str, Field(pattern=r"^[0-9]{5}$")] | None = None
    slots: list[Name] = Field(default_factory=list, max_length=12)

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.earliest > self.latest or len(self.slots) != len(set(self.slots)):
            raise ValueError("Invalid delivery window or duplicate slots")
        return self


class Terms(Input):
    routes: list[Route] = Field(max_length=250)
    free_from: Price | None = Decimal(10000)
    max_kg: int = Field(default=30, ge=1, le=1000, strict=True)
    cod_limit: Price = Decimal(25000)
    cod_fee: Price = Decimal(100)
    attempts: int = Field(default=2, ge=1, le=10, strict=True)
    return_days: int = Field(default=7, ge=1, le=365, strict=True)
    damage_hours: int = Field(default=48, ge=1, le=8760, strict=True)
    evidence: StrictBool = True
    cancellations: StrictBool = True
    notify: StrictBool = True
    wording: dict[Literal["si", "ta", "en"], Text] = Field(min_length=3, max_length=3)

    @model_validator(mode="after")
    def unique(self) -> Self:
        if len({r.code for r in self.routes}) != len(self.routes):
            raise ValueError("Duplicate delivery zone")
        return self


class Proposal(Reason):
    action: Literal["propose"]
    version: int = Field(ge=0, strict=True)
    starts: AwareDatetime | None = None
    terms: Terms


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
    version: int
    active: Revision | None
    pending: Revision | None
    history: list[Revision]


def render(row: Policy) -> Revision:
    return Revision(
        id=row.id,
        version=row.version,
        author=row.author,
        approved_by=row.approved_by,
        proposal=Proposal.model_validate_json(row.content),
    )


def active(db: Session, outlet: str) -> Revision | None:
    at = datetime.now(UTC)
    for row in db.scalars(
        select(Policy)
        .filter_by(outlet=outlet, key=KEY)
        .where(Policy.approved_by.is_not(None))
        .order_by(Policy.version.desc())
    ):
        rev = render(row)
        if not rev.proposal.starts or rev.proposal.starts <= at:
            return rev
    return None


def panel(db: Session, actor: UUID, outlet: str) -> Panel:
    admin(db, actor, outlet)
    rows = list(
        db.scalars(
            select(Policy)
            .filter_by(outlet=outlet, key=KEY)
            .order_by(Policy.version.desc())
        )
    )
    return Panel(
        version=rows[0].version if rows else 0,
        active=active(db, outlet),
        pending=render(rows[0]) if rows and not rows[0].approved_by else None,
        history=[render(p) for p in rows if p.approved_by][:10],
    )


def change(
    db: Session,
    actor: UUID,
    outlet: str,
    data: Proposal | Approval,
    enabled: set[tuple[str, str]],
) -> Revision:
    g = admin(db, actor, outlet)
    head = latest(db, outlet, KEY)
    if isinstance(data, Proposal):
        if g.role != "business_owner":
            raise HTTPException(403)
        if data.version != (head.version if head else 0):
            raise HTTPException(409)
        if data.starts and data.starts <= datetime.now(UTC):
            raise HTTPException(422)
        terms = data.terms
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
        terms = render(head).proposal.terms
        row.approved_by = actor
    for route in terms.routes:
        if ("zone", route.code) not in enabled or (
            route.courier and ("courier", route.courier) not in enabled
        ):
            raise HTTPException(422)
    db.flush()
    record(db, actor, "d06." + data.action, row.id, outlet, data.reason)
    return render(row)
