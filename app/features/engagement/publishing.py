from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.features.catalog.assets import validate
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check
from app.features.records.repository import item

from . import repository as repo
from .models import Entry
from .reporting import metrics
from .schemas import ContentDraft, Delivery, Lesson, Rule, StaffChange, Template

PAGES = {"page", "guide", "recipe"}
STORIES = {"review", "community_recipe"}


def current(
    db: Session, outlet: str, kind: str, slug: str, locale: str
) -> Entry | None:
    return repo.find(db, outlet, kind, locale + "/" + slug)


def validate_display(kind: str, slug: str, body: str) -> None:
    """Constrain public presentation settings even when revising an old draft."""
    if kind != "page":
        return
    if slug == "seasonal-theme":
        check(body in ("classic", "festive"), 422)
    if slug == "agent-example":
        check(body in {str(rate) for rate in range(1, 101)}, 422)


def draft(
    db: Session, outlet: str, actor: UUID, data: ContentDraft | Lesson | Rule | Template
) -> Entry:
    details = data.model_dump(mode="json", exclude={"key", "reason", "action"})
    slot = None
    if isinstance(data, ContentDraft):
        validate_display(data.action, data.slug, data.body)
        if data.media:
            validate(db, outlet, data.media)
        live = current(db, outlet, data.action, data.slug, data.locale)
        check(data.base == (live.details["release"] if live else 0))
    if isinstance(data, Template):
        for line in (data.en, data.si, data.ta):
            rest = line.replace("{name}", "")
            check(rest != line and "{" not in rest and "}" not in rest, 422)
    if isinstance(data, Lesson):
        original = item(db, outlet, data.origin)
        check(original.kind in ("lesson", "quiz") and original.state == "draft")
        slot = str(data.origin)
        d = original.details
        details.update(
            title=d.get("Course") or d.get("title") or d.get("Question"),
            body=d.get("Lesson") or d.get("content") or "",
            question=d.get("question") or d.get("Question"),
            answer=d.get("answer") or d.get("Correct answer"),
            options=d.get("Answer options"),
        )
    return repo.create(db, outlet, actor, data.action, "draft", details, slot)


def eligible(db: Session, row: Entry) -> bool:
    origin = item(db, row.outlet, UUID(row.details["origin"]))
    return origin.kind in ("lesson", "quiz") and origin.state == "draft"


def verify(db: Session, row: Entry) -> None:
    active_account(db, row.owner)
    if row.kind == "course":
        check(eligible(db, row))
    if row.kind not in STORIES:
        require(db, row.owner, row.outlet, "manager", area="engagement")
    if row.reviewer:
        active_account(db, row.reviewer)
        require(db, row.reviewer, row.outlet, *REVIEWERS, area="engagement")


def release(db: Session, row: Entry) -> None:
    verify(db, row)
    d = row.details
    if row.kind in PAGES:
        validate_display(row.kind, d["slug"], d["body"])
        live = current(db, row.outlet, row.kind, d["slug"], d["locale"])
        check(d["base"] == (live.details["release"] if live else 0))
        if live:
            live.slot = None
            repo.change(live, "replaced")
            db.flush()
        row.slot = d["locale"] + "/" + d["slug"]
        repo.change(row, "published", release=d["base"] + 1)
    else:
        repo.change(row, "published")


def change(db: Session, row: Entry, actor: UUID, data: StaffChange | Delivery) -> Entry:
    a = data.action
    d = row.details
    if a == "submit":
        check(row.owner == actor, 403)
        check(row.state == "draft")
        repo.change(row, "submitted")
    elif a in ("approve", "reject"):
        check(actor != row.owner, 403)
        check(row.state == "submitted")
        if a == "approve":
            verify(db, row)
        row.reviewer = actor
        repo.change(row, "approved" if a == "approve" else "rejected")
    elif a == "publish":
        check(row.state == "approved" and row.reviewer)
        release(db, row)
    elif a == "discard":
        check(row.kind in PAGES and row.owner == actor, 403)
        check(row.state in ("draft", "submitted", "approved", "rejected"))
        repo.change(row, "discarded")
    elif a == "unpublish":
        check(row.state == "published")
        repo.change(row, "withdrawn")
    elif a == "dismiss":
        check(row.kind == "flag" and row.state == "open")
        repo.change(row, "dismissed", note=data.reason)
    elif a == "resolve":
        check(row.kind == "task" and row.state == "open")
        repo.change(row, "resolved", note=data.reason)
    elif a == "evaluate":
        check(row.kind == "rule" and row.state == "published")
        verify(db, row)
        value = metrics(db, row.outlet)[d["metric"]]
        threshold = Decimal(d["threshold"])
        match = value >= threshold if d["operator"] == "ge" else value <= threshold
        slot = str(row.id)
        task = repo.find(db, row.outlet, "task", slot)
        if not match:
            if task:
                task.slot = None
                db.flush()
            return row
        return task or repo.create(
            db,
            row.outlet,
            actor,
            "task",
            "open",
            {**d, "value": str(value)},
            slot,
            row.id,
        )
    elif isinstance(data, Delivery):
        check(row.kind == "template" and row.state == "published")
        verify(db, row)
        consent = repo.find(db, row.outlet, "consent", str(data.recipient))
        check(consent and consent.state == "enabled", 403)
        assert consent
        member = active_account(db, data.recipient)
        locale = consent.details["locale"]
        return repo.create(
            db,
            row.outlet,
            member.id,
            "message",
            "unread",
            {
                "title": d["title"],
                "body": d[locale].replace("{name}", member.name),
                "locale": locale,
            },
            f"{row.id}/{member.id}",
            row.id,
        )
    else:
        check(False, 422)
    return row


def references(db: Session, outlet: str, path: str) -> bool:
    from sqlalchemy import select

    return (
        db.scalar(
            select(Entry.id)
            .where(
                Entry.outlet == outlet,
                Entry.kind.in_(PAGES),
                Entry.state == "published",
                Entry.details["media"].astext == path,
            )
            .limit(1)
        )
        is not None
    )
