from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.inventory.commands import check

from .models import Option, Shipment
from .schemas import DeliveryOption


def option(db: Session, outlet: str, kind: str, code: str) -> Option | None:
    return db.scalar(
        select(Option)
        .where(Option.outlet == outlet, Option.kind == kind, Option.code == code)
        .with_for_update()
    )


def snapshot(db: Session, outlet: str, kind: str, code: str) -> DeliveryOption:
    row = option(db, outlet, kind, code)
    if not row or not row.enabled:
        raise HTTPException(409)
    return DeliveryOption.model_validate(row)


def plan(db: Session, id: UUID, source: str, delivery: bool, site: str | None) -> None:
    check(site is None or (not delivery and site != source))
    if site:
        snapshot(db, source, "link", site)
    selected = (
        snapshot(db, site, "site", source).model_dump(mode="json") if site else None
    )
    db.add(
        Shipment(
            order_id=id,
            outlet=source,
            desk=None if delivery else site or source,
            site=selected,
            stage="queued",
            version=0,
        )
    )


def matches(db: Session, id: UUID, site: str | None) -> bool:
    row = db.get_one(Shipment, id)
    return (row.desk if row.site else None) == site


def before_pick(db: Session, id: UUID) -> bool:
    return db.get_one(Shipment, id, with_for_update=True).stage == "queued"
