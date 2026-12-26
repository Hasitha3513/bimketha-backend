"""Bulk and material operations shared with packaging in the caller's transaction."""

from datetime import date
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.features.inventory.commands import check, today

from . import repository


def source(db: Session, outlet: str, order: UUID) -> tuple[UUID, str, date]:
    item = repository.purchase(db, outlet, order)
    if (
        item.state != "available"
        or not item.expiry
        or item.expiry < today()
        or item.recalled
    ):
        raise HTTPException(409)
    return item.product, item.slug, item.expiry


def reserve_inputs(
    db: Session, outlet: str, order: UUID, code: str, grams: int, pouches: int
) -> None:
    repository.unique_lot(db, code)
    item = repository.purchase(db, outlet, order)
    stock = repository.materials(db, outlet)
    check(item.remaining >= grams and stock.pouches >= pouches)
    item.remaining -= grams
    stock.pouches -= pouches


def restore_inputs(
    db: Session, outlet: str, order: UUID, grams: int, pouches: int
) -> None:
    item = repository.purchase(db, outlet, order)
    stock = repository.materials(db, outlet)
    check(stock.pouches + pouches <= 2000000000)
    item.remaining += grams
    stock.pouches += pouches
