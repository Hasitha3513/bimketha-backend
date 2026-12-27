from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.inventory.commands import check

from .models import DayClose, Receipt, Register, Review, Shift


def shift(db: Session, outlet: str, id: UUID) -> Shift:
    row = db.get(Shift, id, with_for_update=True)
    if not row or row.outlet != outlet:
        raise HTTPException(404)
    return row


def enabled(db: Session, outlet: str, device: str) -> tuple[Register, Register]:
    store = db.get(Register, (outlet, ""))
    till = db.get(Register, (outlet, device))
    if not store or not till or not store.active or not till.active:
        raise HTTPException(409, "inactive_terminal")
    return store, till


def active(db: Session, s: Shift) -> tuple[Register, Register]:
    check(not s.closed and not db.get(DayClose, (s.outlet, s.day)))
    return enabled(db, s.outlet, s.device)


def original(db: Session, outlet: str, id: UUID) -> Receipt:
    r = db.get(Receipt, id)
    if not r or r.outlet != outlet:
        raise HTTPException(404)
    return r


def prior(db: Session, outlet: str, device: str, key: UUID) -> Receipt | None:
    return db.scalar(
        select(Receipt).where(
            Receipt.outlet == outlet, Receipt.device == device, Receipt.client_id == key
        )
    )


def conflict(db: Session, outlet: str, device: str, key: UUID) -> Review | None:
    return db.scalar(
        select(Review).where(
            Review.outlet == outlet, Review.device == device, Review.client_id == key
        )
    )


def shifts(
    db: Session, outlet: str, day: date | None = None, actor: UUID | None = None
) -> list[Shift]:
    stmt = select(Shift).where(Shift.outlet == outlet)
    if day:
        stmt = stmt.where(Shift.day == day)
    if actor:
        stmt = stmt.where(Shift.cashier == actor)
    return list(db.scalars(stmt.order_by(Shift.opened.desc())))


def pending(db: Session, ids: list[UUID]) -> bool:
    return bool(
        db.scalar(
            select(Review.id).where(
                Review.shift.in_(ids),
                Review.state.in_(["held", "pending", "approved"]),
                Review.kind != "partial",
            )
        )
    )
