from datetime import datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance.boundaries import window
from app.features.governance.roles import current
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import (
    OPERATORS,
    REVIEWERS,
    check,
    execute,
    lock,
    today,
)
from app.features.inventory.models import Allocation
from app.features.inventory.schemas import Result
from app.features.inventory.service import release_stock
from app.features.warehouse import inputs
from app.features.warehouse import scope as storage
from app.features.warehouse.models import Purchase, SupplyEntry

from . import provenance
from .models import Batch, Slot
from .schemas import (
    Affected,
    BatchView,
    PackagingCommand,
    PackRun,
    Passport,
    ScheduleBatch,
    SlotView,
)


def recall_source(db: Session, source: UUID) -> None:
    for b in db.scalars(
        select(Batch).where(Batch.source == source).order_by(Batch.id).with_for_update()
    ):
        b.recalled = True


def command(db: Session, actor: UUID, outlet: str, data: PackagingCommand) -> Result:
    roles = (
        REVIEWERS
        if data.action in ("release", "reject", "recall", "lift_hold")
        else OPERATORS
    )
    return execute(
        db,
        actor,
        outlet,
        data.action,
        data,
        roles,
        lambda: apply(db, actor, outlet, data),
        area="packaging",
    )


def apply(db: Session, actor: UUID, outlet: str, data: PackagingCommand) -> Result:
    if isinstance(data, PackRun):
        source_product, slug, expiry = inputs.source(db, outlet, data.order)
        product, size = published_pack(db, outlet, slug, data.sku)
        check(product == source_product)
        code, evidence = provenance.capture(db, outlet, data, expiry)
        b = Batch(
            provenance=evidence.model_dump(mode="json") if evidence else None,
            outlet=outlet,
            source=data.order,
            maker=actor,
            code=code,
            sku=data.sku,
            size_g=size,
            units=data.units,
            rejects=data.rejects,
            waste=data.waste,
            expiry=expiry,
        )
        inputs.reserve_inputs(
            db, outlet, data.order, b.code, b.used_g, b.units + b.rejects
        )
        db.add(b)
        db.flush()
        return Result(id=b.id, state=b.state)
    batch = db.scalar(
        select(Batch)
        .where(Batch.outlet == outlet, Batch.id == data.batch)
        .with_for_update()
    )
    if not batch:
        raise HTTPException(404)
    worked = db.scalar(
        select(SupplyEntry.id).filter_by(outlet=outlet, slot="labour:" + str(batch.id))
    )
    if data.action == "cancel_pack":
        check(not worked)
        check(batch.state == "reserved")
        inputs.restore_inputs(
            db, outlet, batch.source, batch.used_g, batch.units + batch.rejects
        )
        batch.state = "cancelled"
    elif data.action == "review":
        check(batch.state == "reserved" and not batch.recalled)
        batch.state = "review"
    elif data.action in ("release", "reject"):
        check(
            batch.state == "review"
            or (
                data.action == "reject"
                and batch.state == "reserved"
                and batch.recalled
                and worked
            )
        )
        check(batch.maker != actor, 403)
        provenance.inspect(db, batch, data, actor)
        if data.action == "release":
            check(not batch.recalled and not batch.held and batch.expiry >= today())
            product, slug, _ = inputs.source(db, outlet, batch.source)
            check(
                published_pack(db, outlet, slug, batch.sku) == (product, batch.size_g)
            )
            batch.state = "released"
            release_stock(db, actor, outlet, batch.id, product, batch.units)
        else:
            batch.state = "rejected"
    else:
        check(batch.state == "released")
        if data.action == "recall":
            check(not batch.recalled)
            batch.recalled = True
        else:
            check(batch.held != (data.action == "hold"))
            batch.held = data.action == "hold"
        return Result(
            id=batch.id,
            state="recalled"
            if batch.recalled
            else "held"
            if batch.held
            else batch.state,
        )
    return Result(id=batch.id, state=batch.state)


def require_packaging(db: Session, actor: UUID, outlet: str) -> None:
    require(db, actor, outlet, *OPERATORS, "reviewer", area="packaging")


def view(db: Session, actor: UUID, outlet: str) -> list[BatchView]:
    require_packaging(db, actor, outlet)
    allowed = storage.batches(db, actor, outlet)
    batches = {
        b.id: BatchView.model_validate(b)
        for b in db.scalars(select(Batch).filter_by(outlet=outlet))
        if allowed is None or b.id in allowed
    }
    if batches:
        for a in db.scalars(
            select(Allocation).where(
                Allocation.outlet == outlet,
                Allocation.batch.in_(batches.keys()),
                Allocation.kind.in_(["order", "pos", "exchange", "transfer"]),
            )
        ):
            batches[a.batch].affected.append(
                Affected(
                    kind=a.kind,
                    reference=a.group_id or a.id,
                    units=a.units,
                    state=a.state,
                )
            )
    return list(batches.values())


def passport(db: Session, code: str) -> Passport:
    row = db.execute(
        select(Batch, Purchase)
        .join(Purchase, Purchase.id == Batch.source)
        .where(Batch.code == code, Batch.state == "released")
    ).first()
    if not row or not row[1].code:
        raise HTTPException(404)
    batch, source = row
    return provenance.public(db, batch, source, today())


def slots(db: Session, actor: UUID, outlet: str) -> list[SlotView]:
    require(db, actor, outlet, *OPERATORS, "reviewer", area="packaging")
    allowed = storage.batches(db, actor, outlet)
    return [
        SlotView.model_validate(s)
        for s in db.scalars(
            select(Slot)
            .join(Batch, Batch.id == Slot.batch)
            .where(
                Batch.outlet == outlet,
                Batch.state.in_(("reserved", "review")),
                ~Batch.recalled,
            )
            .order_by(Slot.day, Slot.start_minute)
        )
        if allowed is None or s.batch in allowed
    ]


def schedule(db: Session, actor: UUID, outlet: str, data: ScheduleBatch) -> Result:
    check(data.start_minute < data.end_minute, 422)
    require(db, actor, outlet, "manager", area="packaging")
    require(db, data.worker, outlet, "warehouse", area="packaging")
    active_account(db, data.worker)

    scope = window(current(db, data.worker, outlet))
    if scope.start and scope.end:
        day = datetime.combine(data.day, time.min, ZoneInfo("Asia/Colombo"))
        check(
            scope.start <= day + timedelta(minutes=data.start_minute)
            and day + timedelta(minutes=data.end_minute) <= scope.end,
            403,
        )
    permitted = storage.batches(db, data.worker, outlet)
    check(permitted is None or data.batch in permitted, 403)

    def reserve() -> Result:
        lock(db, "schedule-worker:" + str(data.worker))
        batch = db.get(Batch, data.batch)
        if not batch or batch.outlet != outlet:
            raise HTTPException(404)
        check(
            batch.state == "reserved"
            and not batch.recalled
            and today() <= data.day <= batch.expiry
        )
        check(
            not db.scalar(
                select(SupplyEntry.id).filter_by(
                    outlet=outlet, slot="labour:" + str(batch.id)
                )
            )
        )
        slot = db.get(Slot, batch.id)
        check((slot.version if slot else 0) == data.version)
        # A worker can hold grants at several outlets. Machines are local.
        clash = db.scalar(
            select(Slot.batch)
            .join(Batch, Batch.id == Slot.batch)
            .where(
                Slot.batch != batch.id,
                Batch.state.in_(("reserved", "review")),
                ~Batch.recalled,
                Slot.day == data.day,
                Slot.start_minute < data.end_minute,
                Slot.end_minute > data.start_minute,
                or_(
                    Slot.worker == data.worker,
                    (Batch.outlet == outlet) & (Slot.machine == data.machine),
                ),
            )
        )
        check(not clash)
        if not slot:
            slot = Slot(batch=batch.id)
            db.add(slot)
        slot.worker, slot.day, slot.machine = data.worker, data.day, data.machine
        slot.start_minute, slot.end_minute = data.start_minute, data.end_minute
        slot.version = data.version + 1
        return Result(id=batch.id, state="scheduled")

    return execute(
        db, actor, outlet, "schedule", data, ("manager",), reserve, area="packaging"
    )
