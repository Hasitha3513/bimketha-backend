from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.packaging.models import Batch

from .commands import check, now, today
from .models import Allocation, Balance, Movement


def usable(b: Batch) -> bool:
    return (
        b.state == "released" and not b.held and not b.recalled and b.expiry >= today()
    )


def move(
    db: Session,
    actor: UUID,
    line: Balance,
    delta: int,
    reserved: int,
    reference: UUID,
    action: str,
) -> None:
    line.units += delta
    line.reserved += reserved
    check(0 <= line.reserved <= line.units <= 2000000000)
    # Counts version physical stock only. Reservation changes cannot alter a physical count.
    if delta:
        line.version += 1
    db.add(
        Movement(
            actor=actor,
            outlet=line.outlet,
            batch=line.batch,
            delta=delta,
            reserved_delta=reserved,
            balance=line.units,
            reserved=line.reserved,
            reference=reference,
            action=action,
            at=now(),
        )
    )


def credit(
    db: Session,
    actor: UUID,
    outlet: str,
    batch: UUID,
    product: UUID,
    units: int,
    reference: UUID,
    action: str,
) -> None:
    line = db.get(Balance, (outlet, batch), with_for_update=True)
    if not line:
        line = Balance(
            outlet=outlet, batch=batch, product=product, units=0, reserved=0, version=0
        )
        db.add(line)
    check(line.product == product)
    move(db, actor, line, units, 0, reference, action)


def expire(db: Session, actor: UUID, outlet: str) -> None:
    for a in db.scalars(
        select(Allocation)
        .where(
            Allocation.outlet == outlet,
            Allocation.state == "reserved",
            Allocation.expires <= now(),
        )
        .order_by(Allocation.batch)
        .with_for_update()
    ):
        line = db.get_one(Balance, (outlet, a.batch), with_for_update=True)
        move(db, actor, line, 0, -a.units, a.id, "expired")
        a.state = "expired"
    db.flush()


def rows(
    db: Session,
    outlet: str,
    batch: UUID | None = None,
    product: UUID | None = None,
    sku: str | None = None,
    write: bool = False,
) -> list[tuple[Balance, Batch]]:
    query = (
        select(Balance, Batch)
        .join(Batch, Batch.id == Balance.batch)
        .where(Balance.outlet == outlet)
    )
    if batch:
        query = query.where(Batch.id == batch)
    if product:
        query = query.where(Balance.product == product, Batch.sku == sku)
    if write:
        query = query.with_for_update()
    result = [(line, b) for line, b in db.execute(query.order_by(Batch.id))]
    return sorted(result, key=lambda pair: (pair[1].expiry, pair[1].code))


def line_for(db: Session, outlet: str, batch: UUID) -> tuple[Balance, Batch]:
    found = rows(db, outlet, batch=batch, write=True)
    if not found:
        raise HTTPException(404)
    return found[0]


def expired_units(db: Session, outlet: str) -> dict[UUID, int]:
    return {
        batch: int(n)
        for batch, n in db.execute(
            select(Allocation.batch, func.sum(Allocation.units))
            .where(
                Allocation.outlet == outlet,
                Allocation.state == "reserved",
                Allocation.expires <= now(),
            )
            .group_by(Allocation.batch)
        )
    }
