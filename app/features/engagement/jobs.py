"""Outbox for reviewed campaigns and threshold checks. No network sends."""

from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now

from . import publishing
from . import repository as repo
from .models import Entry
from .schemas import Delivery, EngagementSchedule, JobControl, StaffChange


def control(
    db: Session, row: Entry, actor: UUID, data: EngagementSchedule | JobControl
) -> Entry:
    if isinstance(data, EngagementSchedule):
        check(row.kind in ("template", "rule") and row.state == "published")
        publishing.verify(db, row)
        check(now() - timedelta(days=1) <= data.due <= now() + timedelta(days=366), 422)
        members = {}
        if row.kind == "template":
            members = {
                str(c.owner): c.version
                for c in repo.rows(db, row.outlet, {"consent"}, state="enabled")
                if data.audience in ("all", c.details["locale"])
            }
            check(members, 422)
        else:
            check(data.audience == "all", 422)
        job = repo.create(
            db,
            row.outlet,
            actor,
            "job",
            "queued",
            {
                "title": row.details.get("title", row.details.get("metric")),
                "source": row.kind,
                "revision": row.version,
                "audience": data.audience,
                "eligible": len(members),
                "due": data.due.isoformat(),
                "attempts": 0,
                "history": [],
            },
            f"{row.id}/{row.version}/{data.due.timestamp()}/{data.audience}",
            row.id,
        )
        job.due_at = data.due
        if members:
            repo.create(
                db,
                row.outlet,
                actor,
                "audience",
                "sealed",
                members,
                str(job.id),
                job.id,
            )
        return job
    check(row.kind == "job" and row.state in ("queued", "retry", "blocked"))
    if data.action == "stop_job":
        row.due_at = None
        repo.change(row, "cancelled", note=data.reason)
    elif data.action == "retry_job":
        check(row.state == "blocked" and row.owner == actor)
        row.due_at = now()
        repo.change(
            row, "queued", attempts=0, note=data.reason, next=row.due_at.isoformat()
        )
    else:
        check(row.due_at and row.due_at <= now())
        execute(db, row)
    return row


def deliver(db: Session, job: Entry) -> dict[str, str | int]:
    active_account(db, job.owner)
    require(db, job.owner, job.outlet, "manager", area="engagement")
    assert job.parent
    row = repo.get(db, job.outlet, job.parent)
    check(row.state == "published" and row.version == job.details["revision"])
    publishing.verify(db, row)
    if row.kind == "rule":
        task = publishing.change(
            db,
            row,
            job.owner,
            StaffChange(
                action="evaluate",
                key=uuid4(),
                reason="Scheduled check",
                target=row.id,
                version=row.version,
            ),
        )
        return {"alert": str(task.id) if task.kind == "task" else "clear"}
    audience = repo.find(db, job.outlet, "audience", str(job.id))
    assert audience
    sent = 0
    for account, version in audience.details.items():
        consent = repo.find(db, job.outlet, "consent", account)
        if not consent or consent.version != version or consent.state != "enabled":
            continue
        if repo.find(db, job.outlet, "message", f"{row.id}/{account}"):
            continue
        try:
            active_account(db, UUID(account))
        except HTTPException as exc:
            if exc.status_code != 404:
                raise
            continue
        publishing.change(
            db,
            row,
            job.owner,
            Delivery(
                action="notify",
                recipient=UUID(account),
                key=uuid4(),
                reason="Scheduled inbox",
                target=row.id,
                version=row.version,
            ),
        )
        sent += 1
    return {"sent": sent, "skipped": len(audience.details) - sent}


def execute(db: Session, job: Entry) -> None:
    attempt = int(job.details["attempts"]) + 1
    outcome: dict[str, str | int]
    try:
        with db.begin_nested():
            outcome = deliver(db, job)
        state = "completed"
    except HTTPException as exc:
        outcome = {"status": exc.status_code}
        state = "retry" if attempt < 3 else "blocked"
    job.due_at = (
        now() + timedelta(minutes=2 ** (attempt - 1)) if state == "retry" else None
    )
    history = job.details["history"] + [
        {"at": now().isoformat(), "state": state, **outcome}
    ]
    repo.change(
        job,
        state,
        attempts=attempt,
        history=history,
        next=job.due_at.isoformat() if job.due_at else None,
    )
    record(
        db,
        job.owner,
        "engagement.job." + state,
        job.id,
        job.outlet,
        "Scheduled execution",
    )


def dispatch(db: Session, outlet: str) -> bool:
    lock(db, "engage:" + outlet)
    job = db.scalar(
        select(Entry)
        .where(
            Entry.outlet == outlet,
            Entry.kind == "job",
            Entry.state.in_(("queued", "retry")),
            Entry.due_at <= now(),
        )
        .order_by(Entry.due_at, Entry.id)
        .limit(1)
    )
    if not job:
        return False
    execute(db, job)
    return True
