from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.features.governance import refunds
from app.features.governance.boundaries import enforce, window
from app.features.governance.roles import current
from app.features.governance.schemas import Scope

from . import repository as repo
from .models import Review, Shift
from .schemas import TillCommand


def allowed(w: Scope, s: Shift) -> bool:
    return (
        (not w.device or w.device == s.device)
        and (not w.start or s.opened >= w.start)
        and (not w.end or s.opened < w.end)
    )


def check_shift(db: Session, actor: UUID, s: Shift) -> None:
    if not allowed(window(current(db, actor, s.outlet)), s):
        raise HTTPException(403)


def verify(db: Session, actor: UUID, outlet: str, data: TillCommand) -> None:
    w = window(current(db, actor, outlet))
    if not (w.device or w.start):
        return
    if data.action in ("configure", "close_day"):
        raise HTTPException(403)
    if data.action == "open" and w.device and data.device != w.device:
        raise HTTPException(403)
    if hasattr(data, "shift"):
        check_shift(db, actor, repo.shift(db, outlet, data.shift))
    if hasattr(data, "receipt"):
        receipt = repo.original(db, outlet, data.receipt)
        check_shift(db, actor, repo.shift(db, outlet, receipt.shift))
    if hasattr(data, "review"):
        r = db.get(Review, data.review)
        if not r or r.outlet != outlet:
            raise HTTPException(404)
        check_shift(db, actor, repo.shift(db, outlet, r.shift))
        if r.receipt:
            check_shift(
                db,
                actor,
                repo.shift(db, outlet, repo.original(db, outlet, r.receipt).shift),
            )


def limit(db: Session, actor: UUID, r: Review) -> None:
    check_shift(db, actor, repo.shift(db, r.outlet, r.shift))
    if r.kind == "discount":
        if not r.estimate:
            raise HTTPException(409)
        enforce(
            db,
            actor,
            r.outlet,
            "discount",
            Decimal(r.payload["amount"]) * 100,
            Decimal(r.estimate["total"]),
        )
    elif r.kind in ("reverse", "partial"):
        if not r.receipt:
            raise HTTPException(409)
        receipt = repo.original(db, r.outlet, r.receipt)
        check_shift(db, actor, repo.shift(db, r.outlet, receipt.shift))
        value = (
            Decimal(r.estimate["original"])
            if r.kind == "partial" and r.estimate
            else receipt.total
        )
        if r.kind == "reverse":
            refunds.check_case(
                db,
                r.outlet,
                "reverse",
                sold=receipt.at,
                restock=r.payload["restock"],
                sealed=r.payload.get("sealed", False),
            )
            enforce(db, actor, r.outlet, "cancellation", value)
        refunds.limit(db, actor, r.outlet, value)
