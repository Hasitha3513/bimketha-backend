from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance.boundaries import enforce
from app.features.governance.roles import supply_costs
from app.features.governance.service import require
from app.features.inventory.commands import OPERATORS, REVIEWERS, check, execute, today
from app.features.inventory.schemas import Result
from app.features.packaging.service import recall_source
from app.features.warehouse import scope as storage

from . import repository as repo
from .models import Materials, Purchase, StorageBin, Supplier
from .schemas import (
    Bin,
    BinView,
    Order,
    OrderView,
    Pouches,
    Receive,
    Relocate,
    SupplierView,
    Vendor,
    WarehouseCommand,
    WarehouseView,
)


def command(db: Session, actor: UUID, outlet: str, data: WarehouseCommand) -> Result:
    roles = (
        REVIEWERS
        if data.action in ("approve_receipt", "reject_receipt", "recall_source")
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
        area="warehouse",
    )


def apply(db: Session, actor: UUID, outlet: str, data: WarehouseCommand) -> Result:
    if isinstance(data, Vendor):
        normalized = data.name.casefold()
        check(
            not db.scalar(
                select(Supplier.id).where(
                    Supplier.outlet == outlet, Supplier.normalized == normalized
                )
            )
        )
        vendor = Supplier(
            name=data.name, normalized=normalized, outlet=outlet, contact=data.contact
        )
        db.add(vendor)
        db.flush()
        return Result(id=vendor.id, state="registered")
    if isinstance(data, Bin):
        check(not db.get(StorageBin, (outlet, data.code)))
        db.add(StorageBin(outlet=outlet, code=data.code, capacity=data.capacity))
        return Result(id=data.key, state="created")
    if isinstance(data, Pouches):
        materials = repo.materials(db, outlet)
        materials.pouches += data.pouches
        check(materials.pouches <= 2000000000)
        return Result(id=data.key, state="received")
    if isinstance(data, Order):
        check(
            db.scalar(
                select(Supplier.id).where(
                    Supplier.outlet == outlet, Supplier.id == data.supplier
                )
            ),
            404,
        )
        check(
            not db.scalar(
                select(Purchase.id).where(
                    Purchase.outlet == outlet, Purchase.reference == data.reference
                )
            )
        )
        product, _ = published_pack(db, outlet, data.slug)
        p = Purchase(
            outlet=outlet,
            reference=data.reference,
            slug=data.slug,
            supplier=data.supplier,
            product=product,
            grams=data.grams,
            cost=data.cost,
        )
        db.add(p)
        db.flush()
        return Result(id=p.id, state=p.state)
    p = repo.purchase(db, outlet, data.order)
    if isinstance(data, Receive):
        check(p.state == "ordered" and data.expiry >= today())
        repo.unique_lot(db, data.code)
        repo.fit(db, outlet, data.bin, p.grams)
        p.code, p.expiry, p.bin, p.received_by = data.code, data.expiry, data.bin, actor
        p.state = "inspection"
    elif data.action == "recall_source":
        check(p.state == "available" and not p.recalled)
        p.recalled = True
        recall_source(db, p.id)
        return Result(id=p.id, state="recalled")
    elif data.action == "return_supplier":
        check(p.state == "rejected")
        p.returned_g = p.grams
        p.state = "returned"
    else:
        check(p.state == "inspection")
        if actor == p.received_by:
            raise HTTPException(403)
        if data.action == "approve_receipt":
            enforce(db, actor, outlet, "purchase", p.cost)
            check(p.expiry and p.expiry >= today())
            p.state = "available"
            p.remaining = p.grams
        else:
            p.state = "rejected"
    return Result(id=p.id, state=p.state)


def view(db: Session, actor: UUID, outlet: str) -> WarehouseView:
    require(db, actor, outlet, *OPERATORS, "reviewer", area="warehouse")
    stock = db.get(Materials, outlet)
    allowed = storage.bins(db, actor, outlet)
    visible = supply_costs(db, actor, outlet)
    return WarehouseView(
        pouches=stock.pouches if stock and not allowed else 0,
        suppliers=[
            SupplierView.model_validate(x)
            for x in db.scalars(select(Supplier).where(Supplier.outlet == outlet))
            if not allowed
        ],
        purchases=[
            OrderView.model_validate(x)
            if visible
            else OrderView.model_validate(x).model_copy(update={"cost": None})
            for x in db.scalars(select(Purchase).where(Purchase.outlet == outlet))
            if not allowed or x.bin in allowed
        ],
        bins=[
            BinView.model_validate(x)
            for x in db.scalars(select(StorageBin).where(StorageBin.outlet == outlet))
            if not allowed or x.code in allowed
        ],
    )


def relocate(db: Session, actor: UUID, outlet: str, data: Relocate) -> Result:
    def move() -> Result:
        lot = repo.purchase(db, outlet, data.order)
        check(
            lot.bin == data.source_bin
            and lot.bin != data.destination_bin
            and lot.state == "available"
            and not lot.recalled
        )
        # Reserved input still occupies space, even when remaining is zero.
        repo.fit(db, outlet, data.destination_bin, repo.occupied(db, lot))
        lot.bin = data.destination_bin
        return Result(id=lot.id, state="relocated")

    return execute(
        db, actor, outlet, "relocate", data, OPERATORS, move, area="warehouse"
    )


def undo_intake(db: Session, outlet: str, order: UUID, receipt: bool) -> None:
    """Called under the outlet lock after independent workspace review."""
    p = repo.purchase(db, outlet, order)
    check(
        p.state == ("inspection" if receipt else "ordered")
        and not p.remaining
        and not p.returned_g
    )
    if receipt:
        # The physical receipt remains traceable. It can only leave by supplier return.
        p.state = "rejected"
    else:
        p.state = "cancelled"
