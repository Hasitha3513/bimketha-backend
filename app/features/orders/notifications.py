"""The committed delivery timestamp publishes the event to the in-app inbox."""

from datetime import timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now

from . import repository as repo
from .models import NoticeRetry
from .schemas import FailedNotice, OrderNotice, RetryNotice, RetryReceipt


def dispatch(db: Session, outlet: str | None = None) -> bool:
    item = repo.pending_notice(db, outlet)
    if not item:
        return False
    event, owner = item
    event.attempts += 1
    event.due = None
    try:
        active_account(db, owner)
    except HTTPException as exc:
        if exc.status_code != 404:
            raise
        event.failure = "recipient_unavailable"
        if event.attempts < 3:
            event.due = now() + timedelta(seconds=30 * 2 ** (event.attempts - 1))
    else:
        event.failure = None
        event.delivered = now()
    return True


def inbox(db: Session, actor: UUID, outlet: str, page: int) -> list[OrderNotice]:
    return [
        OrderNotice.model_validate(e) for e in repo.notices(db, actor, outlet, page)
    ]


def mark_read(db: Session, actor: UUID, outlet: str, event: UUID) -> OrderNotice:
    row = repo.notice(db, outlet, event, actor)
    if row.read_at is None:
        row.read_at = now()
        record(db, actor, "notice.read", event, outlet)
    return OrderNotice.model_validate(row)


def failures(db: Session, actor: UUID, outlet: str, page: int) -> list[FailedNotice]:
    grant = require(db, actor, outlet, "manager", "reviewer", area="orders")
    return [
        FailedNotice.model_validate(e).model_copy(
            update={"can_retry": grant.role == "manager"}
        )
        for e in repo.failed_notices(db, outlet, page)
    ]


def retry(
    db: Session, actor: UUID, outlet: str, event: UUID, data: RetryNotice
) -> RetryReceipt:
    require(db, actor, outlet, "manager", area="orders")
    lock(db, f"notice:{actor}:{data.key}")
    row = repo.notice(db, outlet, event)
    previous = db.get(NoticeRetry, (actor, data.key))
    if previous:
        check(
            previous.event == event
            and previous.cycle == data.cycle
            and previous.reason == data.reason
        )
        return RetryReceipt.model_validate(previous)
    check(row.delivered is None and row.attempts == 3 and row.cycle == data.cycle)
    receipt = NoticeRetry(
        actor=actor,
        key=data.key,
        event=event,
        cycle=data.cycle,
        reason=data.reason,
        at=now(),
    )
    db.add(receipt)
    record(db, actor, "notice.retry", event, outlet, data.reason)
    row.cycle += 1
    row.attempts = 0
    row.failure = None
    row.due = None
    return RetryReceipt.model_validate(receipt)
