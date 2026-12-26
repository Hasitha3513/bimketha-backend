from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Order, Quote


def quote(db: Session, owner: UUID, id: UUID) -> Quote:
    row = db.scalar(select(Quote).where(Quote.owner == owner, Quote.id == id))
    if not row:
        raise HTTPException(404)
    return row


def order(db: Session, owner: UUID, id: UUID, write: bool = False) -> Order:
    query = select(Order).where(Order.owner == owner, Order.id == id)
    row = db.scalar(query.with_for_update() if write else query)
    if not row:
        raise HTTPException(404)
    return row


def history(db: Session, owner: UUID) -> list[tuple[Order, Quote]]:
    query = (
        select(Order, Quote)
        .join(Quote)
        .where(Order.owner == owner, Quote.owner == owner)
        .order_by(Order.created.desc())
    )
    return [(o, q) for o, q in db.execute(query)]
