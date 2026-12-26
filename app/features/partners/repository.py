from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.identity.models import Account
from app.features.inventory.commands import check, now, today

from .models import Agreement, Entry, Proposal


def contract(db: Session, outlet: str, owner: UUID, kind: str) -> Agreement | None:
    return db.scalar(
        select(Agreement).where(
            Agreement.owner == owner, Agreement.outlet == outlet, Agreement.kind == kind
        )
    )


def enabled(db: Session, a: Agreement) -> bool:
    user = db.get(Account, a.owner)
    return bool(user and user.active and a.active and a.starts <= today() <= a.ends)


def active(db: Session, outlet: str, owner: UUID, kind: str) -> Agreement:
    a = contract(db, outlet, owner, kind)
    if not a or not enabled(db, a):
        raise HTTPException(403)
    return a


def request(db: Session, outlet: str, id: UUID) -> Proposal:
    row = db.get(Proposal, id)
    if not row or row.outlet != outlet:
        raise HTTPException(404)
    return row


def proposals(db: Session, outlet: str, owner: UUID | None = None) -> list[Proposal]:
    stmt = select(Proposal).where(Proposal.outlet == outlet)
    if owner:
        stmt = stmt.where(Proposal.owner == owner)
    return list(db.scalars(stmt.order_by(Proposal.created.desc())))


def entries(db: Session, outlet: str, owner: UUID | None = None) -> list[Entry]:
    stmt = select(Entry).where(Entry.outlet == outlet)
    if owner:
        stmt = stmt.where(Entry.owner == owner)
    return list(db.scalars(stmt.order_by(Entry.created, Entry.id)))


def draft(
    db: Session,
    outlet: str,
    actor: UUID,
    owner: UUID,
    kind: str,
    snapshot: dict[str, Any],
    amount: Decimal = Decimal(0),
    parent: UUID | None = None,
) -> Proposal:
    check(abs(amount) < Decimal("1e18"))
    row = Proposal(
        id=uuid4(),
        maker=actor,
        owner=owner,
        outlet=outlet,
        kind=kind,
        state="pending",
        amount=amount,
        parent=parent,
        snapshot=snapshot,
        created=now(),
    )
    db.add(row)
    return row
