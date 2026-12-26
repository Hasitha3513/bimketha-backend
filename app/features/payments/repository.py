from uuid import UUID

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from .models import Callback, Payment, Refund


def history(
    db: Session, actor: UUID, outlet: str | None
) -> list[tuple[Payment, Refund | None]]:
    scope = Payment.outlet == outlet if outlet else Payment.owner == actor
    latest = (
        select(Refund.id)
        .where(Refund.payment_id == Payment.id)
        .order_by(Refund.created.desc())
        .limit(1)
        .correlate(Payment)
        .scalar_subquery()
    )
    rows = db.execute(
        select(Payment, Refund)
        .outerjoin(Refund, Refund.id == latest)
        .where(scope)
        .order_by(Payment.created.desc())
    )
    return [(p, r) for p, r in rows]


def prior_callback(db: Session, id: UUID) -> Callback | None:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext('callback'),hashtext(:id))"),
        {"id": str(id)},
    )
    return db.get(Callback, id)


def events(db: Session, outlet: str) -> list[Callback]:
    return list(
        db.scalars(
            select(Callback)
            .join(Payment)
            .where(Payment.outlet == outlet)
            .order_by(Callback.received.desc())
        )
    )
