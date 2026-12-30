"""D08. Outlet refund rules are additional to D10 permissions and limits."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field, StrictBool, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.identity.schemas import Input
from app.features.identity.service import active_account

from .audit import record
from .boundaries import enforce
from .models import Policy
from .repository import latest
from .roles import admin, current
from .schemas import Reason

KEY = "d08:refunds"
Money = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Kind = Literal["full", "partial", "reverse", "same", "different", "returned"]


class Rules(Input):
    exchanges: StrictBool = False
    store_credit: StrictBool = False
    full: StrictBool = True
    partial: StrictBool = True
    reverse: StrictBool = True
    returned: StrictBool = True
    same: StrictBool = True
    different: StrictBool = True
    restock: StrictBool = True
    evidence: StrictBool = True
    pos_days: int = Field(default=7, ge=1, le=365, strict=True)
    branch: Money = Decimal(10000)
    general: Money = Decimal(50000)
    difference: Money | None = None

    @model_validator(mode="after")
    def tiers(self) -> Self:
        if self.branch > self.general:
            raise ValueError("Branch limit exceeds general limit")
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
    db.flush()
    record(db, actor, "d08." + data.action, row.id, outlet, data.reason)
    return render(row)


def rules(db: Session, outlet: str) -> Rules | None:
    row = db.scalar(
        select(Policy)
        .filter_by(outlet=outlet, key=KEY)
        .where(Policy.approved_by.is_not(None))
        .order_by(Policy.version.desc())
        .limit(1)
    )
    return render(row).proposal.rules if row else None


def check_case(
    db: Session,
    outlet: str,
    kind: Kind,
    *,
    sold: datetime | None = None,
    restock: bool = False,
    sealed: bool = False,
) -> Rules | None:
    policy = rules(db, outlet)
    if policy:
        if not getattr(policy, kind) or (
            sold and datetime.now(UTC) > sold + timedelta(days=policy.pos_days)
        ):
            raise HTTPException(409, "Refund outside approved policy")
        if restock and not (policy.restock and sealed):
            raise HTTPException(
                409, "Only verified sealed saleable stock may be returned"
            )
    return policy


def limit(
    db: Session, actor: UUID, outlet: str, amount: Decimal, prior: Decimal = Decimal(0)
) -> None:
    policy = rules(db, outlet)
    if policy:
        amount += prior
        role = current(db, actor, outlet).role
        cap = policy.general if role == "general_manager" else policy.branch
        if role != "business_owner" and (cap == 0 or amount > cap):
            raise HTTPException(403)
    enforce(db, actor, outlet, "refund", amount)


def proof(
    db: Session, actor: UUID, outlet: str, target: UUID, reference: str | None
) -> None:
    policy = rules(db, outlet)
    if policy and policy.evidence and not reference:
        raise HTTPException(422, "Refund evidence reference required")
    if reference:
        record(db, actor, "d08.evidence", target, outlet, reference)
