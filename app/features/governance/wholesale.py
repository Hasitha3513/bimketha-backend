"""D14. Independently approved outlet wholesale rules."""

from typing import Literal, Self
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field, StrictBool, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.identity.schemas import Input
from app.features.identity.service import active_account

from .audit import record
from .models import Policy
from .repository import latest
from .roles import admin
from .schemas import Reason

KEY = "d14:wholesale"


class Rules(Input):
    enabled: StrictBool = False
    ceiling: int = Field(default=50000, ge=0, le=100000000, strict=True)
    days: int = Field(default=14, ge=1, le=365, strict=True)
    partial: StrictBool = True
    reminder: int = Field(default=3, ge=0, le=364, strict=True)
    review_days: int = Field(default=7, ge=1, le=90, strict=True)
    overrides: StrictBool = True
    hours: int = Field(default=24, ge=1, le=168, strict=True)
    writeoffs: StrictBool = False

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.reminder >= self.days or (self.enabled and not self.ceiling):
            raise ValueError(
                "Select a reminder before the due date and a positive credit ceiling when enabled"
            )
        return self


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
    db.flush()
    record(db, actor, "d14." + data.action, row.id, outlet, data.reason)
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
