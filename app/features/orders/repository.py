from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Event, MailJob, MailPreference, MailTemplateEvent, Order, Quote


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


def pending_notice(db: Session, outlet: str | None) -> tuple[Event, UUID] | None:
    query = (
        select(Event, Order.owner)
        .join(Order)
        .join(Quote)
        .where(
            Event.delivered.is_(None),
            Event.attempts < 3,
            Event.due.is_(None) | (Event.due <= func.now()),
        )
        .order_by(Event.created, Event.id)
        .limit(1)
        .with_for_update(of=Event, skip_locked=True)
    )
    if outlet is not None:
        query = query.where(Quote.outlet == outlet)
    row = db.execute(query).first()
    return (row[0], row[1]) if row else None


def notices(db: Session, owner: UUID, outlet: str, page: int) -> list[Event]:
    return list(
        db.scalars(
            select(Event)
            .join(Order)
            .join(Quote)
            .where(
                Order.owner == owner,
                Quote.owner == owner,
                Quote.outlet == outlet,
                Event.delivered.is_not(None),
            )
            .order_by(Event.created.desc(), Event.id.desc())
            .offset(page * 25)
            .limit(25)
        )
    )


def notice(db: Session, outlet: str, event: UUID, owner: UUID | None = None) -> Event:
    query = (
        select(Event)
        .join(Order)
        .join(Quote)
        .where(Event.id == event, Quote.outlet == outlet)
    )
    if owner is not None:
        query = query.where(
            Order.owner == owner, Quote.owner == owner, Event.delivered.is_not(None)
        )
    row = db.scalar(query.with_for_update(of=Event))
    if not row:
        raise HTTPException(404)
    return row


def failed_notices(db: Session, outlet: str, page: int) -> list[Event]:
    return list(
        db.scalars(
            select(Event)
            .join(Order)
            .join(Quote)
            .where(
                Quote.outlet == outlet, Event.delivered.is_(None), Event.attempts == 3
            )
            .order_by(Event.created, Event.id)
            .offset(page * 25)
            .limit(25)
        )
    )


def preference(db: Session, owner: UUID, outlet: str) -> MailPreference | None:
    return db.scalar(
        select(MailPreference)
        .where(MailPreference.owner == owner, MailPreference.outlet == outlet)
        .order_by(MailPreference.version.desc())
        .limit(1)
    )


def ready_mail(
    db: Session, outlet: str | None
) -> tuple[MailJob, Event, MailPreference] | None:
    query = (
        select(MailJob, Event, MailPreference)
        .select_from(MailJob)
        .join(Event)
        .join(MailPreference, MailPreference.id == MailJob.preference)
        .where(MailJob.status == "queued", MailJob.due <= func.now())
        .order_by(MailJob.due, MailJob.event)
        .limit(1)
        .with_for_update(of=MailJob, skip_locked=True)
    )
    if outlet is not None:
        query = query.where(MailPreference.outlet == outlet)
    row = db.execute(query).first()
    return (row[0], row[1], row[2]) if row else None


def mail_history(
    db: Session, owner: UUID, outlet: str, page: int
) -> list[tuple[MailJob, Event]]:
    query = (
        select(MailJob, Event)
        .select_from(MailJob)
        .join(Event)
        .join(Order)
        .join(Quote)
        .where(Order.owner == owner, Quote.owner == owner, Quote.outlet == outlet)
        .order_by(Event.created.desc(), Event.id.desc())
        .limit(25)
        .offset(page * 25)
    )
    return [(job, event) for job, event in db.execute(query)]


def published_template(db: Session, outlet: str) -> MailTemplateEvent | None:
    return db.scalar(
        select(MailTemplateEvent)
        .where(
            MailTemplateEvent.outlet == outlet, MailTemplateEvent.action == "publish"
        )
        .order_by(MailTemplateEvent.version.desc())
        .limit(1)
    )


def template_history(
    db: Session, outlet: str, page: int = 0
) -> list[MailTemplateEvent]:
    return list(
        db.scalars(
            select(MailTemplateEvent)
            .where(MailTemplateEvent.outlet == outlet)
            .order_by(MailTemplateEvent.version.desc())
            .offset(page * 25)
            .limit(25)
        )
    )
