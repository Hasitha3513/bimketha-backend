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
    check(space(db, row))
    return DeliveryOption.model_validate(row)


def plan(
    db: Session,
    id: UUID,
    source: str,
    delivery: bool,
    site: str | None,
    zone: str | None = None,
) -> None:
    check(site is None or (not delivery and site != source))
    if site:
        snapshot(db, source, "link", site)
    selected = (
        snapshot(db, site, "site", source).model_dump(mode="json") if site else None
    )
    db.add(
        Shipment(
            order_id=id,
            zone=zone,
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


def space(db: Session, row: Option) -> bool:
    from sqlalchemy import func, or_

    from app.features.inventory.commands import now
    from app.features.orders.models import Order

    if row.capacity is None:
        return True
    scope = (
        (Shipment.outlet == row.outlet, Shipment.zone == row.code)
        if row.kind == "zone"
        else (Shipment.outlet == row.code, Shipment.desk == row.outlet)
    )
    busy = db.scalar(
        select(func.count())
        .select_from(Shipment)
        .join(Order)
        .where(
            *scope,
            Shipment.stage.in_(
                [
                    "queued",
                    "picked",
                    "packed",
                    "ready",
                    "dispatched",
                    "failed",
                    "cancel_requested",
                ]
            ),
            or_(
                Order.state.in_(["paid", "cod"]),
                (Order.state == "pending") & (Order.expires > now()),
            ),
        )
    )
    return (busy or 0) < row.capacity


def zones(db: Session, outlet: str, address: str) -> list[Option]:
    import re

    rows = list(
        db.scalars(
            select(Option).filter_by(outlet=outlet, kind="zone").order_by(Option.code)
        )
    )
    return [
        row
        for row in rows
        if row.enabled
        and space(db, row)
        and row.location
        and re.search(
            r"(?<!\w)" + re.escape(row.location.casefold()) + r"(?!\w)",
            address.casefold(),
        )
    ]


def configured(db: Session, outlet: str) -> bool:
    return (
        db.scalar(select(Option.id).filter_by(outlet=outlet, kind="zone")) is not None
    )
