from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance.boundaries import enforce
from app.features.governance.roles import supply_costs
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import (
    OPERATORS,
    REVIEWERS,
    check,
    execute,
    lock,
    now,
    today,
)
from app.features.inventory.models import Balance, Movement
from app.features.inventory.repository import usable
from app.features.inventory.schemas import Result
from app.features.packaging.models import Batch, Slot
from app.features.warehouse import scope as storage

from . import repository, service
from .models import Supplier, SupplyEntry
from .schemas import (
    Award,
    DeskCommand,
    DeskView,
    Labour,
    Order,
    Reconciliation,
    ReturnBulk,
    SupplierOffer,
    SupplyHistory,
)


def command(db: Session, actor: UUID, outlet: str, data: DeskCommand) -> Result:
    roles = REVIEWERS if isinstance(data, Award) else OPERATORS
    return execute(
        db,
        actor,
        outlet,
        data.action,
        data,
        roles,
        lambda: apply(db, actor, outlet, data),
        area="warehouse",
    )


def apply(db: Session, actor: UUID, outlet: str, data: DeskCommand) -> Result:
    def unique(slot: str) -> str:
        check(not db.scalar(select(SupplyEntry.id).filter_by(outlet=outlet, slot=slot)))
        return slot

    entry = SupplyEntry(
        id=uuid4(),
        outlet=outlet,
        actor=actor,
        action=data.action,
        at=now(),
        details=data.model_dump(mode="json", exclude={"key", "action"}),
    )
    if isinstance(data, SupplierOffer):
        check(
            db.scalar(select(Supplier.id).filter_by(outlet=outlet, id=data.supplier)),
            404,
        )
        published_pack(db, outlet, data.slug)
        check(data.valid_until >= today())
        unique("award:" + data.request)
        entry.slot = unique("offer:" + data.reference)
        entry.target = data.supplier
        for prior in db.scalars(
            select(SupplyEntry)
            .filter_by(outlet=outlet, action="offer")
            .where(SupplyEntry.details["request"].astext == data.request)
        ):
            check(
                prior.details["slug"] == data.slug
                and prior.details["grams"] == data.grams
            )
        state = "quoted"
    elif isinstance(data, Award):
        offer = db.scalar(
            select(SupplyEntry).filter_by(id=data.offer, outlet=outlet, action="offer")
        )
        if not offer:
            raise HTTPException(404)
        check(offer.actor != actor, 403)
        active_account(db, offer.actor)
        require(db, offer.actor, outlet, *OPERATORS, area="warehouse", action="offer")
        d = offer.details
        check(d["valid_until"] >= today().isoformat())
        enforce(db, actor, outlet, "purchase", Decimal(d["cost"]))
        entry.slot = unique("award:" + d["request"])
        entry.details.update(request=d["request"])
        po = service.apply(
            db,
            actor,
            outlet,
            Order(
                action="order",
                key=data.key,
                reason=data.reason,
                reference=data.reference,
                supplier=offer.target,
                grams=d["grams"],
                cost=d["cost"],
                slug=d["slug"],
            ),
        )
        entry.target = po.id
        state = po.state
    elif isinstance(data, ReturnBulk):
        lot = repository.purchase(db, outlet, data.order)
        check(lot.state in ("available", "rejected"))
        if lot.state == "available":
            check(data.grams <= lot.remaining)
            lot.remaining -= data.grams
        check(lot.returned_g + data.grams <= lot.grams)
        lot.returned_g += data.grams
        if lot.returned_g == lot.grams:
            lot.state = "returned"
        entry.target = lot.id
        entry.details.update(code=lot.code, returned_g=lot.returned_g)
        state = "returned" if lot.state == "returned" else "part_returned"
    else:
        b = db.scalar(
            select(Batch).filter_by(id=data.batch, outlet=outlet).with_for_update()
        )
        if not b:
            raise HTTPException(404)
        entry.target = b.id
        entry.details.update(
            code=b.code, sku=b.sku, expiry=b.expiry.isoformat(), size_g=b.size_g
        )
        if isinstance(data, Labour):
            slot = db.get(Slot, b.id)
            if not slot:
                raise HTTPException(409)
            check(
                b.state == "reserved"
                and not b.recalled
                and slot.version == data.version
                and data.minutes <= slot.end_minute - slot.start_minute
                and slot.day <= today() <= b.expiry
            )
            check(actor == slot.worker or actor == b.maker, 403)
            require(db, slot.worker, outlet, "warehouse", area="packaging")
            active_account(db, slot.worker)
            entry.slot = unique("labour:" + str(b.id))
            cost = (data.hourly * data.minutes / 60).quantize(
                Decimal(".01"), rounding=ROUND_HALF_UP
            )
            entry.details.update(
                worker=str(slot.worker),
                cost=str(cost),
                machine=slot.machine,
                day=slot.day.isoformat(),
            )
            state = "recorded"
        else:
            check(usable(b) and data.copies <= min(200, b.units))
            state = "labelled"
    db.add(entry)
    return Result(id=entry.target if isinstance(data, Award) else entry.id, state=state)


def view(db: Session, actor: UUID, outlet: str) -> DeskView:
    require(db, actor, outlet, *OPERATORS, "reviewer", area="warehouse")
    lock(db, "outlet:" + outlet)
    history = [
        SupplyHistory.model_validate(e)
        for e in db.scalars(
            select(SupplyEntry).filter_by(outlet=outlet).order_by(SupplyEntry.at)
        )
    ]
    allowed = storage.batches(db, actor, outlet)
    if allowed is not None:
        history = [event for event in history if event.target in allowed]
    if not supply_costs(db, actor, outlet):
        for event in history:
            event.details = {
                k: v for k, v in event.details.items() if k not in {"cost", "hourly"}
            }
    totals: dict[UUID, list[int]] = {}
    for batch, action, delta in db.execute(
        select(Movement.batch, Movement.action, func.sum(Movement.delta))
        .where(Movement.outlet == outlet)
        .group_by(Movement.batch, Movement.action, Movement.delta > 0)
    ):
        row = totals.setdefault(batch, [0, 0, 0])
        if action == "approve_count":
            row[2] += delta
        elif delta > 0:
            row[0] += delta
        else:
            row[1] -= delta
    balances = []
    for line in db.scalars(select(Balance).filter_by(outlet=outlet)):
        if allowed is not None and line.batch not in allowed:
            continue
        received, issued, adjusted = totals.get(line.batch, [0, 0, 0])
        balances.append(
            Reconciliation(
                batch=line.batch,
                receipts=received,
                issues=issued,
                adjustments=adjusted,
                closing=line.units,
                matches=received - issued + adjusted == line.units,
            )
        )
    return DeskView(history=history, balances=balances)
