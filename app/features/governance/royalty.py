"""D02. Independently approved outlet royalty rules."""

from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field, StrictBool, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.schemas import Label
from app.features.identity.schemas import Input
from app.features.identity.service import active_account

from .audit import record
from .models import Policy
from .repository import latest
from .roles import admin
from .schemas import Reason

KEY = "d02:royalty"


class Rules(Input):
    enabled: StrictBool = True
    rate: Decimal = Field(default=Decimal(5), gt=0, le=100, decimal_places=2)
    due_day: int = Field(default=10, ge=1, le=31, strict=True)
    offsets: StrictBool = True
    web: StrictBool = True
    pos: StrictBool = True
    signed_reference: Label | None = None
    agreement: UUID | None = None
    agreement_version: int | None = Field(default=None, ge=1, strict=True)
    threshold: Decimal | None = Field(
        default=None, gt=0, max_digits=18, decimal_places=2
    )
    upper_rate: Decimal | None = Field(default=None, ge=0, le=100, decimal_places=2)

    @model_validator(mode="after")
    def validate_terms(self) -> Self:
        if (self.threshold is None) != (self.upper_rate is None) or (
            self.enabled and not (self.pos or self.web)
        ):
            raise ValueError("Select a channel and supply both tier fields or neither")
        return self


class Contract(BaseModel):
    id: UUID
    version: int
    owner: UUID
    name: str


def contract(db: Session, outlet: str) -> Contract | None:
    from app.features.partners import repository
    from app.features.partners.models import Agreement

    a = db.scalar(
        select(Agreement).filter_by(outlet=outlet, kind="franchise", active=True)
    )
    if a and repository.enabled(db, a):
        return Contract(id=a.id, owner=a.owner, version=a.version, name=a.terms["name"])
    return None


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
    contract: Contract | None
    defaults: Rules
    version: int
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
        defaults=Rules(),
        contract=contract(db, outlet),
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
    lock(db, "partners:" + outlet)
    rules = render(row).proposal.rules
    a = contract(db, outlet)
    if rules.enabled and (
        not a
        or not rules.signed_reference
        or (rules.agreement, rules.agreement_version) != (a.id, a.version)
        or a.owner in (actor, row.author)
    ):
        raise HTTPException(409, "Signed active franchise agreement required")
    db.flush()
    record(db, actor, "d02." + data.action, row.id, outlet, data.reason)
    return render(row)


def active(db: Session, outlet: str) -> Revision | None:
    row = db.scalar(
        select(Policy)
        .filter_by(outlet=outlet, key=KEY)
        .where(Policy.approved_by.is_not(None))
        .order_by(Policy.version.desc())
        .limit(1)
    )
    return render(row) if row else None
