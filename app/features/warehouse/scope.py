"""Storage boundaries follow the current source lot, never a client warehouse label."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.boundaries import window
from app.features.governance.roles import current
from app.features.inventory.models import Allocation
from app.features.inventory.schemas import Command
from app.features.packaging.models import Batch

from .models import Purchase


def bins(db: Session, actor: UUID, outlet: str) -> list[str]:
    return window(current(db, actor, outlet)).bins


def batches(db: Session, actor: UUID, outlet: str) -> set[UUID] | None:
    allowed = bins(db, actor, outlet)
    if not allowed:
        return None
    return set(
        db.scalars(
            select(Batch.id)
            .join(Purchase, Purchase.id == Batch.source)
            .where(Purchase.outlet == outlet, Purchase.bin.in_(allowed))
        )
    )


def check_command(
    db: Session, actor: UUID, outlet: str, action: str, data: Command
) -> None:
    allowed = bins(db, actor, outlet)
    if not allowed:
        return
    source = getattr(data, "order", None)
    batch = getattr(data, "batch", None)
    allocation = getattr(data, "allocation", None)
    if allocation:
        batch = db.scalar(select(Allocation.batch).filter_by(id=allocation))
    if batch:
        source = db.scalar(select(Batch.source).filter_by(id=batch))
    if source:
        lot = db.scalar(
            select(Purchase).filter_by(id=source, outlet=outlet).with_for_update()
        )
        if (
            lot
            and lot.bin in allowed
            and getattr(data, "destination_bin", lot.bin) in allowed
        ):
            return
    # Unassigned receipts, pooled stock and outlet-wide operations need a full grant.
    raise HTTPException(403)
