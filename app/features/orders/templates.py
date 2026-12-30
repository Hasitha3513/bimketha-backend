from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now

from . import repository as repo
from .models import MailTemplateEvent
from .schemas import (
    MailCopy,
    MailPreview,
    MailTranslations,
    TemplateCommand,
    TemplateDesk,
    TemplateEntry,
)

SAMPLE_ORDER = UUID(int=1)
STAFF = ("manager", "reviewer")
SUBJECT = {"en": "Order update", "si": "ඇණවුමේ තත්ත්වය", "ta": "ஆர்டர் நிலை"}
STATES = {
    "cod": ("Cash due on delivery", "භාර දීමේදී ගෙවිය යුතුයි", "வழங்கும்போது செலுத்தவும்"),
    "pending": ("Pending payment", "ගෙවීම අපේක්ෂිතයි", "பணம் செலுத்தப்படவில்லை"),
    "paid": ("Paid", "ගෙවා ඇත", "பணம் செலுத்தப்பட்டது"),
    "cancelled": ("Cancelled", "අවලංගු කර ඇත", "ரத்து செய்யப்பட்டது"),
    "expired": ("Expired", "කල් ඉකුත් වී ඇත", "காலாவதியானது"),
    "refunded": ("Refunded", "මුදල් ආපසු ගෙවා ඇත", "பணம் திருப்பி வழங்கப்பட்டது"),
}


def content(row: MailTemplateEvent | None) -> MailTranslations:
    if row:
        return MailTranslations.model_validate(row.content)
    return MailTranslations.model_validate(
        {
            locale: MailCopy(subject=subject, body=subject + " #{order_id}\n{state}")
            for locale, subject in SUBJECT.items()
        }
    )


def preview(
    data: MailTranslations, locale: str, state: str, order: UUID = SAMPLE_ORDER
) -> MailPreview:
    line: MailCopy = getattr(data, locale)
    label = STATES[state][("en", "si", "ta").index(locale)]
    return MailPreview(
        subject=line.subject,
        body=line.body.replace("{order_id}", str(order)).replace("{state}", label),
    )


def desk(db: Session, actor: UUID, outlet: str, page: int) -> TemplateDesk:
    grant = require(db, actor, outlet, *STAFF, area="orders")
    live = repo.published_template(db, outlet)
    return TemplateDesk(
        actor=actor,
        role=grant.role,
        defaults=content(None),
        published=TemplateEntry.model_validate(live) if live else None,
        history=[
            TemplateEntry.model_validate(e)
            for e in repo.template_history(db, outlet, page)
        ],
    )


def verify(db: Session, row: MailTemplateEvent, *roles: str) -> None:
    active_account(db, row.actor)
    check(
        require(db, row.actor, row.outlet, *roles, area="orders").id == row.grant_id,
        403,
    )


def command(
    db: Session, actor: UUID, outlet: str, data: TemplateCommand
) -> TemplateEntry:
    lock(db, f"mail-template-key:{actor}:{data.key}")
    lock(db, "mail-template:" + outlet)
    action = data.action
    roles = STAFF if action in ("approve", "reject") else ("manager",)
    grant = require(db, actor, outlet, *roles, area="orders")
    previous = db.scalar(
        select(MailTemplateEvent).where(
            MailTemplateEvent.actor == actor, MailTemplateEvent.key == data.key
        )
    )
    if previous:
        check(
            previous.outlet == outlet
            and previous.version == data.version + 1
            and previous.action == action
            and previous.reason == data.reason
            and (not data.content or data.content == content(previous))
        )
        return TemplateEntry.model_validate(previous)
    rows = repo.template_history(db, outlet)
    last = rows[0] if rows else None
    check(data.version == (last.version if last else 0))
    uid = uuid4()
    if data.content:
        check(not last or last.action in ("publish", "withdraw", "reject", "draft"))
        draft = uid
        copy = data.content
    else:
        check(last)
        assert last
        draft = last.draft_id
        copy = content(last)
        maker = db.get_one(MailTemplateEvent, draft)
        if action == "submit":
            check(last.action == "draft")
            check(maker.actor == actor and maker.grant_id == grant.id, 403)
        elif action in ("approve", "reject"):
            check(last.action == "submit")
            check(maker.actor != actor, 403)
            if action == "approve":
                verify(db, maker, "manager")
        elif action == "publish":
            check(last.action == "approve")
            check(actor != last.actor, 403)
            verify(db, maker, "manager")
            verify(db, last, *STAFF)
        else:
            check(last.action in ("draft", "submit", "approve"))
    row = MailTemplateEvent(
        id=uid,
        actor=actor,
        grant_id=grant.id,
        outlet=outlet,
        key=data.key,
        version=data.version + 1,
        action=action,
        reason=data.reason,
        content=copy.model_dump(),
        draft_id=draft,
        at=now(),
    )
    db.add(row)
    record(db, actor, "mail.template." + action, uid, outlet, data.reason)
    return TemplateEntry.model_validate(row)
