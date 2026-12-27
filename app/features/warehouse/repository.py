from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.inventory.commands import check, lock
from app.features.packaging.models import Batch

from .models import Materials, Purchase, StorageBin


def purchase(db: Session, outlet: str, id: UUID) -> Purchase:
    p = db.scalar(
        select(Purchase)
        .where(Purchase.id == id, Purchase.outlet == outlet)
        .with_for_update()
    )
    if not p:
        raise HTTPException(404)
    return p


def unique_lot(db: Session, code: str) -> None:
    lock(db, "lot:" + code)
    check(not db.scalar(select(Purchase.id).where(Purchase.code == code)))
    check(not db.scalar(select(Batch.id).where(Batch.code == code)))


def materials(db: Session, outlet: str) -> Materials:
    stock = db.get(Materials, outlet)
    if not stock:
        stock = Materials(outlet=outlet, pouches=0)
        db.add(stock)
    return stock


def fit(db: Session, outlet: str, code: str, grams: int) -> None:
    bin = db.get(StorageBin, (outlet, code))
    if not bin:
        raise HTTPException(404)
    used = (
        db.scalar(
            select(func.sum(Purchase.grams - Purchase.returned_g)).where(
                Purchase.outlet == outlet,
                Purchase.bin == code,
                Purchase.state != "returned",
            )
        )
        or 0
    )
    # Reserved input still occupies space until its run is finalized.
    consumed = (
        db.scalar(
            select(func.sum((Batch.units + Batch.rejects) * Batch.size_g + Batch.waste))
            .join(Purchase, Purchase.id == Batch.source)
            .where(
                Purchase.outlet == outlet,
                Purchase.bin == code,
                Batch.state.in_(["released", "rejected"]),
            )
        )
        or 0
    )
    check(used - consumed + grams <= bin.capacity)


def occupied(db: Session, lot: Purchase) -> int:
    consumed = db.scalar(
        select(
            func.sum((Batch.units + Batch.rejects) * Batch.size_g + Batch.waste)
        ).where(Batch.source == lot.id, Batch.state.in_(["released", "rejected"]))
    )
    return lot.grams - lot.returned_g - (consumed or 0)
