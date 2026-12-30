from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance.boundaries import enforce
from app.features.governance.service import require
from app.features.packaging.models import Batch
from app.features.warehouse import scope as storage
from app.features.warehouse.models import Purchase

from . import repository as repo
from .commands import OPERATORS, REVIEWERS, check, execute, lock, now
from .models import Allocation, Movement
from .schemas import (
    AllocationView,
    Count,
    Damage,
    Decision,
    Entry,
    InventoryView,
    PickLot,
    ReservationDecision,
    Reserve,
    Result,
    StockCommand,
    StockLine,
)


def release_stock(
    db: Session, actor: UUID, outlet: str, batch: UUID, product: UUID, units: int
) -> None:
    repo.credit(db, actor, outlet, batch, product, units, batch, "release")


def command(db: Session, actor: UUID, outlet: str, data: StockCommand) -> Result:
    roles = (
        REVIEWERS
        if data.action
        in ("approve_count", "reject_count", "release_damage", "discard_damage")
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
        area="inventory",
    )


def reserve(db: Session, actor: UUID, outlet: str, data: Reserve) -> Result:
    group = uuid4()
    allocate(
        db,
        actor,
        outlet,
        data.slug,
        data.sku,
        data.units,
        group,
        now() + timedelta(minutes=data.minutes),
        "reservation",
    )
    return Result(id=group, state="reserved")


def begin_checkout(db: Session, owner: UUID, outlet: str) -> None:
    lock(db, "outlet:" + outlet)
    repo.expire(db, owner, outlet)


def allocate(
    db: Session,
    actor: UUID,
    outlet: str,
    slug: str,
    sku: str,
    units: int,
    group: UUID,
    expires: datetime,
    kind: str = "order",
) -> None:
    product, size = published_pack(db, outlet, slug, sku)
    left = units
    for line, b in repo.rows(db, outlet, product=product, sku=sku, write=True):
        if not repo.usable(b) or b.size_g != size:
            continue
        take = min(left, line.units - line.reserved)
        if take:
            db.add(
                Allocation(
                    id=uuid4(),
                    group_id=group,
                    owner=actor,
                    outlet=outlet,
                    batch=b.id,
                    units=take,
                    kind=kind,
                    state="reserved",
                    expires=expires,
                )
            )
            repo.move(db, actor, line, 0, take, group, "reserve")
            left -= take
        if not left:
            break
    check(left == 0)


def release_order(
    db: Session, owner: UUID, outlet: str, order: UUID, expired: bool
) -> None:
    lock(db, "outlet:" + outlet)
    allocations = list(
        db.scalars(
            select(Allocation)
            .where(
                Allocation.outlet == outlet,
                Allocation.owner == owner,
                Allocation.group_id == order,
                Allocation.kind == "order",
            )
            .order_by(Allocation.batch)
            .with_for_update()
        )
    )
    check(allocations)
    for item in allocations:
        if expired and item.state == "expired":
            continue
        check(item.state == "reserved")
        line, _ = repo.line_for(db, outlet, item.batch)
        item.state = "expired" if expired else "cancelled"
        repo.move(db, owner, line, 0, -item.units, order, item.state)


def settle(db: Session, actor: UUID, outlet: str, data: ReservationDecision) -> Result:
    items = list(
        db.scalars(
            select(Allocation)
            .where(
                Allocation.outlet == outlet,
                Allocation.group_id == data.group,
                Allocation.kind == "reservation",
            )
            .order_by(Allocation.batch)
            .with_for_update()
        )
    )
    check(items, 404)
    consume = data.action == "consume"
    for a in items:
        check(a.state == "reserved" and a.expires and a.expires > now())
        line, b = repo.line_for(db, outlet, a.batch)
        if consume:
            check(repo.usable(b))
            source = db.get_one(Purchase, b.source)
            check(
                published_pack(db, outlet, source.slug, b.sku)
                == (line.product, b.size_g)
            )
        repo.move(
            db, actor, line, -a.units if consume else 0, -a.units, a.id, data.action
        )
        a.state = "consumed" if consume else "cancelled"
    return Result(id=data.group, state="consumed" if consume else "cancelled")


def apply(db: Session, actor: UUID, outlet: str, data: StockCommand) -> Result:
    repo.expire(db, actor, outlet)
    if isinstance(data, Reserve):
        return reserve(db, actor, outlet, data)
    if isinstance(data, ReservationDecision):
        return settle(db, actor, outlet, data)
    if isinstance(data, Decision):
        return decide(db, actor, outlet, data)
    line, b = repo.line_for(db, outlet, data.batch)
    a = Allocation(id=uuid4(), outlet=outlet, batch=b.id, owner=actor, kind=data.action)
    if isinstance(data, Count):
        check(
            line.version == data.version
            and data.counted >= line.reserved
            and line.units != data.counted
        )
        a.version = line.version
        a.units = abs(line.units - data.counted)
        a.counted = data.counted
        a.state = "pending"
    elif isinstance(data, Damage):
        a.units = data.units
        a.state = "quarantined"
        a.destination = b.outlet
        repo.move(db, actor, line, -a.units, 0, a.id, "damage")
    else:
        check(outlet != data.destination and repo.usable(b))
        a.destination = data.destination
        a.quote = data.quote
        a.units = data.units
        a.state = "quoted"
        repo.move(db, actor, line, 0, a.units, a.id, "transfer")
    db.add(a)
    return Result(id=a.id, state=a.state)


def decide(db: Session, actor: UUID, outlet: str, data: Decision) -> Result:
    action = data.action
    destination = action in (
        "accept",
        "receive_transfer",
        "receive_damage",
        "release_damage",
        "discard_damage",
    )
    scope = Allocation.destination if destination else Allocation.outlet
    a = db.scalar(
        select(Allocation)
        .where(Allocation.id == data.allocation, scope == outlet)
        .with_for_update()
    )
    if not a:
        raise HTTPException(404)
    b = db.get_one(Batch, a.batch, with_for_update=True)
    if action == "accept" and a.quote is not None:
        enforce(db, actor, outlet, "stock", a.quote)
    if action in ("approve_count", "accept", "discard_damage"):
        lot = db.get_one(Purchase, b.source)
        enforce(
            db,
            actor,
            outlet,
            "write_off" if action == "discard_damage" else "stock",
            lot.cost * a.units * b.size_g,
            Decimal(lot.grams),
        )
    if action in ("approve_count", "reject_count"):
        check(a.kind == "count" and a.state == "pending")
        check(actor != a.owner, 403)
        if action == "approve_count":
            line, _ = repo.line_for(db, outlet, b.id)
            check(line.version == a.version and a.counted is not None)
            repo.move(db, actor, line, (a.counted or 0) - line.units, 0, a.id, action)
            a.state = "approved"
        else:
            a.state = "rejected"
    elif action == "accept":
        check(a.state == "quoted" and repo.usable(b))
        check(actor != a.owner, 403)
        source = db.get_one(Purchase, b.source)
        _, size = published_pack(db, outlet, source.slug, b.sku)
        check(size == b.size_g)
        a.state = "accepted"
    elif action in ("cancel_transfer", "dispatch"):
        check(a.state in ("quoted", "accepted"))
        dispatch = action == "dispatch"
        if dispatch:
            check(a.state == "accepted" and repo.usable(b))
        line, _ = repo.line_for(db, outlet, b.id)
        repo.move(db, actor, line, -a.units if dispatch else 0, -a.units, a.id, action)
        a.state = "sent" if dispatch else "cancelled"
    elif action == "receive_transfer":
        check(a.state == "sent")
        source = db.get_one(Purchase, b.source)
        product, size = published_pack(db, outlet, source.slug, b.sku)
        check(size == b.size_g)
        repo.credit(db, actor, outlet, b.id, product, a.units, a.id, action)
        a.state = "received"
    elif action == "return_damage":
        check(a.state == "quarantined")
        a.state = "returning"
    elif action == "receive_damage":
        check(a.state == "returning")
        a.state = "inspection"
    else:
        check(a.state == "inspection" and a.kind == "damage")
        check(actor != a.owner, 403)
        if action == "release_damage":
            check(repo.usable(b))
            source = db.get_one(Purchase, b.source)
            repo.credit(db, actor, outlet, b.id, source.product, a.units, a.id, action)
            a.state = "released"
        else:
            a.state = "discarded"
    return Result(id=a.id, state=a.state)


def view(db: Session, actor: UUID, outlet: str) -> InventoryView:
    require(db, actor, outlet, *OPERATORS, "reviewer", area="inventory")
    lock(db, "outlet:" + outlet)
    allowed = storage.batches(db, actor, outlet)
    expired = repo.expired_units(db, outlet)
    lines = []
    for line, b in repo.rows(db, outlet):
        if allowed is not None and b.id not in allowed:
            continue
        held = line.reserved - expired.get(b.id, 0)
        lines.append(
            StockLine(
                batch=b.id,
                product=line.product,
                code=b.code,
                expiry=b.expiry,
                size_g=b.size_g,
                recalled=b.recalled,
                held=b.held,
                sku=b.sku,
                units=line.units,
                reserved=held,
                available=line.units - held if repo.usable(b) else 0,
                version=line.version,
                blocked=not repo.usable(b),
            )
        )
    items = []
    for row in db.scalars(
        select(Allocation).where(
            or_(Allocation.outlet == outlet, Allocation.destination == outlet)
        )
    ):
        if allowed is not None and row.batch not in allowed:
            continue
        item = AllocationView.model_validate(row)
        if item.state == "reserved" and item.expires and item.expires <= now():
            item.state = "expired"
        items.append(item)
    history = db.scalars(
        select(Movement)
        .where(Movement.outlet == outlet)
        .order_by(Movement.at.desc())
        .limit(200)
    )
    return InventoryView(
        stock=lines,
        allocations=items,
        movements=[
            Entry.model_validate(m)
            for m in history
            if allowed is None or m.batch in allowed
        ],
    )


def retain_paid_order(db: Session, owner: UUID, outlet: str, order: UUID) -> bool:
    """Preserve exactly the original FEFO holds for future handover."""
    lock(db, "outlet:" + outlet)
    items = list(
        db.scalars(
            select(Allocation)
            .where(
                Allocation.outlet == outlet,
                Allocation.owner == owner,
                Allocation.group_id == order,
                Allocation.kind == "order",
            )
            .order_by(Allocation.batch)
            .with_for_update()
        )
    )
    if not items:
        return False
    for item in items:
        line, batch = repo.line_for(db, outlet, item.batch)
        if (
            item.state != "reserved"
            or not item.expires
            or item.expires <= now()
            or not repo.usable(batch)
            or line.reserved < item.units
        ):
            return False
    if any(item.expires is None or item.expires <= now() for item in items):
        return False
    for item in items:
        item.expires = None
    return True


def fulfillment_stock(
    db: Session, actor: UUID, outlet: str, order: UUID, action: str
) -> None:
    """Move only the original lots, under the same lock as counts and recall."""
    lock(db, "outlet:" + outlet)
    items = list(
        db.scalars(
            select(Allocation)
            .where(
                Allocation.group_id == order,
                Allocation.kind == "order",
                Allocation.outlet == outlet,
            )
            .order_by(Allocation.batch)
            .with_for_update()
        )
    )
    check(items)
    for item in items:
        line, batch = repo.line_for(db, outlet, item.batch)
        if action in ("pick", "pack", "dispatch", "collect"):
            check(
                item.state == "reserved" and item.expires is None and repo.usable(batch)
            )
            if action in ("dispatch", "collect"):
                repo.move(db, actor, line, -item.units, -item.units, order, action)
                item.state = "issued"
        elif action in ("deliver", "retry"):
            check(item.state == "issued" and repo.usable(batch))
        elif action == "uncollected":
            check(item.state == "reserved" and item.expires is None)
            repo.move(db, actor, line, -item.units, -item.units, order, action)
            item.state = "inspection"
        elif action == "receive":
            check(item.state == "issued")
            item.state = "inspection"
        elif action in ("restock", "discard"):
            check(item.state == "inspection")
            if action == "restock":
                check(repo.usable(batch))
                repo.move(db, actor, line, item.units, 0, order, action)
            item.state = "restocked" if action == "restock" else "discarded"
        else:
            raise ValueError(action)


def pick_list(db: Session, outlet: str, order: UUID) -> list[PickLot]:
    rows = db.execute(
        select(Allocation, Batch)
        .join(Batch)
        .where(
            Allocation.outlet == outlet,
            Allocation.kind == "order",
            Allocation.group_id == order,
        )
        .order_by(Batch.expiry, Batch.code)
    )
    return [
        PickLot(code=b.code, sku=b.sku, units=a.units, state=a.state) for a, b in rows
    ]


def till_issue(
    db: Session,
    actor: UUID,
    outlet: str,
    receipt: UUID,
    slug: str,
    sku: str,
    units: int,
    *,
    sample: bool = False,
) -> list[dict[str, str | int]]:
    issued: list[dict[str, str | int]] = []
    product, size = published_pack(db, outlet, slug, sku)
    for line, batch in repo.rows(db, outlet, product=product, sku=sku, write=True):
        if not repo.usable(batch) or batch.size_g != size:
            continue
        take = min(units, line.units - line.reserved)
        if take:
            db.add(
                Allocation(
                    id=uuid4(),
                    group_id=receipt,
                    owner=actor,
                    outlet=outlet,
                    batch=batch.id,
                    units=take,
                    kind="sample" if sample else "pos",
                    state="issued",
                )
            )
            issued.append({"batch": str(batch.id), "units": take})
            repo.move(
                db,
                actor,
                line,
                -take,
                0,
                receipt,
                "sample_issue" if sample else "pos_sale",
            )
            units -= take
        if units == 0:
            return issued
    raise HTTPException(409)


def till_reverse(
    db: Session,
    actor: UUID,
    outlet: str,
    receipt: UUID,
    restock: bool,
    *,
    sample: bool = False,
) -> None:
    rows = list(
        db.scalars(
            select(Allocation)
            .where(
                Allocation.group_id == receipt,
                Allocation.kind == ("sample" if sample else "pos"),
                Allocation.outlet == outlet,
            )
            .order_by(Allocation.batch)
            .with_for_update()
        )
    )
    check(rows)
    for item in rows:
        check(item.state == "issued")
        if restock:
            line, batch = repo.line_for(db, outlet, item.batch)
            check(repo.usable(batch))
            repo.move(
                db,
                actor,
                line,
                item.units,
                0,
                receipt,
                "sample_return" if sample else "pos_reversal",
            )
        item.state = "restocked" if restock else "discarded"


def release_units(
    db: Session,
    actor: UUID,
    outlet: str,
    order: UUID,
    product: UUID,
    sku: str,
    units: int,
    reference: UUID,
) -> None:
    lock(db, "outlet:" + outlet)
    left = units
    for item in db.scalars(
        select(Allocation)
        .filter_by(group_id=order, kind="order", outlet=outlet)
        .order_by(Allocation.batch)
        .with_for_update()
    ):
        line, batch = repo.line_for(db, outlet, item.batch)
        if line.product != product or batch.sku != sku:
            continue
        check(item.state == "reserved" and item.expires is None)
        take = min(item.units, left)
        repo.move(db, actor, line, 0, -take, reference, "partial_refund")
        if take == item.units:
            item.kind = "credit"
            item.state = "cancelled"
        else:
            item.units -= take
        left -= take
        if not left:
            return
    check(False)


def exchange_hold(
    db: Session, actor: UUID, outlet: str, case: UUID, *, issue: bool
) -> list[dict[str, str | int]]:
    result: list[dict[str, str | int]] = []
    for a in db.scalars(
        select(Allocation)
        .filter_by(group_id=case, outlet=outlet, kind="exchange")
        .order_by(Allocation.batch)
        .with_for_update()
    ):
        if not issue and a.state == "expired":
            continue
        check(a.state == "reserved")
        line, batch = repo.line_for(db, outlet, a.batch)
        if issue:
            check(a.expires and a.expires > now() and repo.usable(batch))
        repo.move(
            db,
            actor,
            line,
            -a.units if issue else 0,
            -a.units,
            case,
            "exchange_issue" if issue else "exchange_release",
        )
        a.state = "issued" if issue else "cancelled"
        result.append({"batch": str(a.batch), "sku": batch.sku, "units": a.units})
    return result


def exchange_return(
    db: Session,
    actor: UUID,
    outlet: str,
    case: UUID,
    receipt: UUID,
    batch_id: UUID,
    units: int,
    restock: bool,
) -> None:
    original = db.scalar(
        select(Allocation)
        .filter_by(
            group_id=receipt, batch=batch_id, outlet=outlet, kind="pos", state="issued"
        )
        .with_for_update()
    )
    check(original and 0 < units <= original.units)
    assert original
    if restock:
        line, batch = repo.line_for(db, outlet, batch_id)
        check(repo.usable(batch))
        repo.move(db, actor, line, units, 0, case, "exchange_return")
    state = "restocked" if restock else "quarantined"
    if units == original.units:
        original.state = state
    else:
        original.units -= units
        db.add(
            Allocation(
                id=uuid4(),
                outlet=outlet,
                group_id=receipt,
                owner=original.owner,
                kind="pos",
                batch=batch_id,
                units=units,
                state=state,
            )
        )
