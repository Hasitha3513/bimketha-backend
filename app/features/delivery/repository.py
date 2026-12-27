from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.features.orders.models import Order, Quote

from .models import Option, Shipment, Step


def shipment(db: Session, id: UUID) -> Shipment:
    row = db.get(Shipment, id, with_for_update=True)
    if not row:
        raise HTTPException(404)
    return row


def history(db: Session, id: UUID) -> list[Step]:
    return list(
        db.scalars(select(Step).where(Step.order_id == id).order_by(Step.version))
    )


def queue(db: Session, outlet: str) -> list[tuple[Shipment, Quote]]:
    rows = db.execute(
        select(Shipment, Quote)
        .join(Order, Shipment.order_id == Order.id)
        .join(Quote, Order.quote_id == Quote.id)
        .where(
            or_(Shipment.outlet == outlet, Shipment.desk == outlet),
            or_(
                Order.state.in_(["paid", "cod"]),
                Shipment.stage.in_(["refunded", "cancelled"]),
            ),
        )
        .order_by(Order.created.desc())
    )
    return [(s, q) for s, q in rows]


def own(db: Session, actor: UUID) -> list[Shipment]:
    return list(
        db.scalars(
            select(Shipment)
            .join(Order)
            .where(
                Order.owner == actor,
                or_(
                    Order.state.in_(["paid", "cod"]),
                    Shipment.stage.in_(["refunded", "cancelled"]),
                    Shipment.desk != Shipment.outlet,
                ),
            )
            .order_by(Order.created.desc())
        )
    )


def directory_sites(db: Session, source: str) -> set[UUID]:
    """Mutually enabled counters, independent of temporary checkout capacity."""
    links = select(Option.code).where(
        Option.kind == "link", Option.outlet == source, Option.enabled
    )
    return set(
        db.scalars(
            select(Option.id).where(
                Option.kind == "site",
                Option.enabled,
                Option.code == source,
                Option.outlet.in_(links),
            )
        )
    )
