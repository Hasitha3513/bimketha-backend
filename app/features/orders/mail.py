"""Opt-in order email. The sandbox mailbox is transactional and has no network transport."""

from datetime import timedelta
from email.message import EmailMessage
from email.policy import SMTP
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now

from . import repository as repo
from . import templates
from .models import Event, MailAttempt, MailJob, MailPreference, MailTemplateEvent
from .schemas import ChangeMail, MailHistory, MailResult, MailSettings


def render(event: Event, locale: str, template: MailTemplateEvent | None = None) -> str:
    message = EmailMessage(policy=SMTP)
    message["Message-ID"] = f"<{event.id}@orders.example.invalid>"
    message["From"] = "orders@example.invalid"
    message["To"] = "sandbox@example.invalid"
    rendered = templates.preview(
        templates.content(template), locale, event.state, event.order_id
    )
    message["Subject"] = rendered.subject
    message.set_content(rendered.body)
    return message.as_string()


def settings(db: Session, owner: UUID, outlet: str) -> MailSettings:
    row = repo.preference(db, owner, outlet)
    return (
        MailSettings.model_validate(row, from_attributes=True)
        if row
        else MailSettings(enabled=False, locale="en", version=0)
    )


def change(db: Session, owner: UUID, outlet: str, data: ChangeMail) -> MailSettings:
    lock(db, f"order-mail:{owner}")
    previous = db.scalar(
        select(MailPreference).where(
            MailPreference.owner == owner, MailPreference.key == data.key
        )
    )
    if previous:
        check(
            previous.outlet == outlet
            and previous.version == data.version + 1
            and previous.enabled == data.enabled
            and previous.locale == data.locale
        )
        return MailSettings.model_validate(previous, from_attributes=True)
    check(settings(db, owner, outlet).version == data.version)
    row = MailPreference(
        id=uuid4(),
        owner=owner,
        outlet=outlet,
        key=data.key,
        version=data.version + 1,
        enabled=data.enabled,
        locale=data.locale,
        at=now(),
    )
    db.add(row)
    record(db, owner, "order.mail.preference", row.id, outlet)
    return MailSettings.model_validate(row, from_attributes=True)


def enqueue(db: Session, owner: UUID, outlet: str, event: Event) -> None:
    pref = repo.preference(db, owner, outlet)
    if pref and pref.enabled:
        published = repo.published_template(db, outlet)
        db.add(
            MailJob(
                event=event.id,
                preference=pref.id,
                due=event.created,
                template_id=published.id if published else None,
            )
        )


def dispatch(db: Session, outlet: str | None = None) -> bool:
    item = repo.ready_mail(db, outlet)
    if not item:
        return False
    job, event, pref = item
    lock(db, f"order-mail:{pref.owner}")
    current = repo.preference(db, pref.owner, pref.outlet)
    job.attempts += 1
    at = now()
    message = None
    if not current or not current.enabled or current.id != pref.id:
        outcome = job.status = "cancelled"
    else:
        try:
            active_account(db, pref.owner)
            template = (
                db.get_one(MailTemplateEvent, job.template_id)
                if job.template_id
                else None
            )
            message = render(event, pref.locale, template)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            outcome = "recipient_unavailable"
            if job.attempts >= 3:
                job.status = "failed"
            else:
                job.due = at + timedelta(seconds=30 * job.attempts)
        else:
            outcome = job.status = "captured"
    db.add(
        MailAttempt(
            event=event.id, number=job.attempts, at=at, outcome=outcome, message=message
        )
    )
    return True


def history(db: Session, owner: UUID, outlet: str, page: int) -> list[MailHistory]:
    rows = repo.mail_history(db, owner, outlet, page)
    attempts: dict[UUID, list[MailResult]] = {e.id: [] for _, e in rows}
    if rows:
        for a in db.scalars(
            select(MailAttempt)
            .where(MailAttempt.event.in_(list(attempts)))
            .order_by(MailAttempt.number)
        ):
            attempts[a.event].append(MailResult.model_validate(a))
    return [
        MailHistory(
            event=e.id,
            order_id=e.order_id,
            state=e.state,
            created=e.created,
            status=j.status,
            next_attempt=j.due if j.status == "queued" else None,
            attempts=attempts[e.id],
        )
        for j, e in rows
    ]
