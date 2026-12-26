from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack

from .models import Cart, Merge
from .schemas import CartView, Guest, Item, SetLine


def read(db: Session, owner: UUID, outlet: str) -> CartView:
    row = db.get(Cart, (owner, outlet))
    return (
        CartView.model_validate(row)
        if row
        else CartView(outlet=outlet, version=0, items=[])
    )


def store(db: Session, owner: UUID, view: CartView) -> CartView:
    if len(view.items) > 50:
        raise HTTPException(409)
    row = db.get(Cart, (owner, view.outlet))
    if not row:
        row = Cart(owner=owner, outlet=view.outlet)
        db.add(row)
    row.version = view.version + 1
    row.items = [line.model_dump() for line in view.items]
    return CartView.model_validate(row)


def set_line(db: Session, owner: UUID, data: SetLine) -> CartView:
    view = read(db, owner, data.outlet)
    if view.version != data.version:
        raise HTTPException(409)
    view.items = [x for x in view.items if (x.slug, x.sku) != (data.slug, data.sku)]
    if data.units:
        published_pack(db, data.outlet, data.slug, data.sku)
        view.items.append(Item(slug=data.slug, sku=data.sku, units=data.units))
    return store(db, owner, view)


def merge(db: Session, owner: UUID, data: Guest) -> CartView:
    view = read(db, owner, data.outlet)
    payload = [x.model_dump() for x in data.items]
    # A guest key can only be claimed once, even across simultaneous sign-ins.
    claim = (
        insert(Merge)
        .values(owner=owner, outlet=data.outlet, key=data.key, items=payload)
        .on_conflict_do_nothing()
        .returning(Merge.key)
    )
    if db.scalar(claim) is None:
        previous = db.get_one(Merge, data.key)
        if (
            previous.owner != owner
            or previous.outlet != data.outlet
            or previous.items != payload
        ):
            raise HTTPException(409)
        return view
    combined = {(x.slug, x.sku): x.units for x in view.items}
    for line in data.items:
        key = (line.slug, line.sku)
        published_pack(db, data.outlet, *key)
        combined[key] = combined.get(key, 0) + line.units
        if combined[key] > 999:
            raise HTTPException(409)
    view.items = [Item(slug=k[0], sku=k[1], units=n) for k, n in combined.items()]
    return store(db, owner, view)


def clear(db: Session, owner: UUID, outlet: str, version: int) -> None:
    view = read(db, owner, outlet)
    if view.version != version:
        raise HTTPException(409)
    view.items = []
    store(db, owner, view)
