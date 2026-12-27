from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.features.inventory.commands import check, now

from .models import Case


def cases(db: Session, outlet: str, owner: UUID | None = None) -> list[Case]:
    query = select(Case).where(Case.outlet == outlet)
    if owner:
        query = query.where(
            Case.maker == owner,
            Case.kind.in_(["settings", "sample", "spotlight", "lead", "document"]),
        )
    else:
        query = query.where(Case.kind != "settings")
    return list(db.scalars(query.order_by(Case.created, Case.id)))


def get(db: Session, outlet: str, target: UUID, version: int) -> Case:
    row = db.get(Case, target, with_for_update=True)
    if not row or row.outlet != outlet:
        raise HTTPException(404)
    check(row.version == version)
    return row


def find(db: Session, outlet: str, kind: str, ref: str) -> Case | None:
    return db.scalar(
        select(Case).where(
            Case.outlet == outlet, Case.kind == kind, Case.reference == ref
        )
    )


def create(
    db: Session,
    outlet: str,
    actor: UUID,
    kind: str,
    state: str,
    details: dict[str, Any],
    ref: str | None = None,
    amount: Decimal | None = None,
) -> Case:
    if ref:
        check(not find(db, outlet, kind, ref))
    row = Case(
        id=uuid4(),
        outlet=outlet,
        maker=actor,
        kind=kind,
        state=state,
        details=details,
        reference=ref,
        version=1,
        amount=amount,
        created=now(),
    )
    db.add(row)
    return row


def balance(db: Session, outlet: str) -> Decimal:
    return db.scalar(
        select(func.sum(Case.amount)).where(
            Case.outlet == outlet,
            Case.kind == "voucher",
            or_(
                Case.state == "posted",
                and_(Case.amount < 0, Case.state.in_(["pending", "approved"])),
            ),
        )
    ) or Decimal(0)


def current_spotlight(db: Session, outlet: str, agent: UUID) -> Case | None:
    return db.scalar(
        select(Case).where(
            Case.outlet == outlet,
            Case.kind == "spotlight",
            Case.state == "posted",
            Case.details["agent"].astext == str(agent),
        )
    )
