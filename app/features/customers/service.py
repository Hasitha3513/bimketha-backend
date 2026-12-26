from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance.audit import record

from .models import Address, Saved
from .schemas import AddressView, Bookmark, EditAddress, NewAddress


def owned(db: Session, owner: UUID, id: UUID) -> Address:
    row = db.scalar(
        select(Address).where(
            Address.id == id, Address.owner == owner, ~Address.archived
        )
    )
    if not row:
        raise HTTPException(404)
    return row


def addresses(db: Session, owner: UUID) -> list[AddressView]:
    return [
        AddressView.model_validate(a)
        for a in db.scalars(
            select(Address)
            .where(Address.owner == owner, ~Address.archived)
            .order_by(Address.id)
        )
    ]


def create(db: Session, owner: UUID, data: NewAddress) -> AddressView:
    row = db.scalar(
        select(Address).where(Address.owner == owner, Address.key == data.key)
    )
    if row:
        if (
            row.archived
            or row.version != 1
            or NewAddress.model_validate(row, from_attributes=True) != data
        ):
            raise HTTPException(409)
    else:
        row = Address(owner=owner, **data.model_dump())
        db.add(row)
        db.flush()
        record(db, owner, "address.created", row.id)
    return AddressView.model_validate(row)


def change(
    db: Session, owner: UUID, id: UUID, version: int, data: EditAddress | None
) -> AddressView:
    row = owned(db, owner, id)
    if row.version != version:
        raise HTTPException(409)
    if data:
        row.recipient, row.phone, row.address = data.recipient, data.phone, data.address
    else:
        row.archived = True
    row.version += 1
    record(db, owner, "address.updated" if data else "address.removed", id)
    return AddressView.model_validate(row)


def saved(db: Session, owner: UUID, outlet: str) -> list[Bookmark]:
    return [
        Bookmark(outlet=outlet, slug=s.slug, sku=s.sku, saved=True)
        for s in db.scalars(
            select(Saved)
            .where(Saved.owner == owner, Saved.outlet == outlet)
            .order_by(Saved.slug, Saved.sku)
        )
    ]


def bookmark(db: Session, owner: UUID, data: Bookmark) -> list[Bookmark]:
    row = db.get(Saved, (owner, data.outlet, data.slug, data.sku))
    if data.saved and not row:
        published_pack(db, data.outlet, data.slug, data.sku)
        db.add(Saved(owner=owner, outlet=data.outlet, slug=data.slug, sku=data.sku))
    if not data.saved and row:
        db.delete(row)
    return saved(db, owner, data.outlet)
