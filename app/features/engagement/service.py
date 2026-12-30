from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.delivery.repository import directory_sites
from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.inventory.commands import REVIEWERS, check, lock, now

from . import jobs, publishing, subscriptions
from . import repository as repo
from .models import Entry, Event
from .schemas import (
    Attempt,
    Consent,
    ContentDraft,
    ContentEdit,
    EngagementSchedule,
    EngagementView,
    Gift,
    JobControl,
    Lesson,
    MemberChange,
    MemberCommand,
    Refill,
    Rule,
    StaffCommand,
    Story,
    Template,
)


def public(db: Session, outlet: str, locale: str) -> list[EngagementView]:
    result = []
    counters: set[str] | None = None
    for row in repo.rows(db, outlet, repo.PUBLIC, state="published"):
        if row.details["locale"] != locale:
            continue
        if row.kind == "page" and row.details["slug"].startswith("outlet-"):
            if counters is None:
                counters = {
                    "outlet-" + str(site) for site in directory_sites(db, outlet)
                }
            if row.details["slug"] not in counters:
                continue
        if row.kind == "course" and not publishing.eligible(db, row):
            continue
        view = EngagementView.model_validate(row)
        view.details = {
            k: v
            for k, v in row.details.items()
            if k
            in {
                "title",
                "body",
                "question",
                "options",
                "locale",
                "slug",
                "media",
                "rating",
                "release",
            }
        }
        result.append(view)
    return result


def assistant(db: Session, outlet: str, locale: str, q: str) -> list[EngagementView]:
    terms = q.casefold().split()
    return [
        r
        for r in public(db, outlet, locale)
        if r.kind in publishing.PAGES
        and all(
            term in (r.details["title"] + " " + r.details["body"]).casefold()
            for term in terms
        )
    ][:10]


def member(db: Session, outlet: str, actor: UUID, data: MemberCommand) -> Entry:
    if isinstance(data, (Gift, Refill)):
        return subscriptions.create(db, outlet, actor, data)
    if isinstance(data, Story):
        published_pack(db, outlet, data.slug)
        return repo.create(
            db,
            outlet,
            actor,
            data.action,
            "submitted",
            data.model_dump(mode="json", exclude={"reason", "action", "key"}),
        )
    if isinstance(data, Consent):
        consent = repo.find(db, outlet, "consent", str(actor))
        state = "enabled" if data.enabled else "disabled"
        check(data.version == (consent.version if consent else 0))
        if not consent:
            return repo.create(
                db, outlet, actor, "consent", state, {"locale": data.locale}, str(actor)
            )
        repo.change(consent, state, locale=data.locale)
        return consent
    if isinstance(data, Attempt) or data.action == "flag":
        target = repo.get(db, outlet, data.target)
        check(target.kind in repo.PUBLIC and target.state == "published", 404)
        check(target.version == data.version)
        slot = f"{target.id}/{actor}"
        if isinstance(data, Attempt):
            check(target.kind == "course" and publishing.eligible(db, target), 422)
            check(
                target.details["answer"].strip().casefold() == data.answer.casefold(),
                422,
            )
            return repo.create(
                db,
                outlet,
                actor,
                "certificate",
                "awarded",
                {"title": target.details["title"]},
                slot,
                target.id,
            )
        check(target.kind in publishing.STORIES and target.owner != actor, 403)
        return repo.create(
            db, outlet, actor, "flag", "open", {"reason": data.reason}, slot, target.id
        )
    row = repo.get(db, outlet, data.target, actor)
    check(row.version == data.version)
    if isinstance(data, ContentEdit):
        check(row.kind in publishing.STORIES and row.state == "rejected")
        row.reviewer = None
        repo.change(row, "submitted", title=data.title, body=data.body)
    elif data.action in ("read", "archive"):
        check(row.kind == "message" and row.state != "archived")
        repo.change(row, "read" if data.action == "read" else "archived")
    else:
        return subscriptions.update(db, row, data)
    return row


def staff(db: Session, outlet: str, actor: UUID, data: StaffCommand) -> Entry:
    if isinstance(data, (ContentDraft, Lesson, Template, Rule)):
        return publishing.draft(db, outlet, actor, data)
    row = repo.get(db, outlet, data.target)
    check(row.kind in repo.STAFF and row.kind != "consent", 404)
    check(row.version == data.version)
    if isinstance(data, ContentEdit):
        check(row.kind in publishing.PAGES and row.owner == actor, 403)
        check(row.state in ("draft", "rejected"))
        publishing.validate_display(row.kind, row.details["slug"], data.body)
        row.reviewer = None
        repo.change(row, "draft", title=data.title, body=data.body)
        return row
    if isinstance(data, (EngagementSchedule, JobControl)):
        return jobs.control(db, row, actor, data)
    return publishing.change(db, row, actor, data)


def command(
    db: Session,
    outlet: str,
    actor: UUID,
    data: MemberCommand | StaffCommand,
    admin: bool,
) -> EngagementView:
    lock(db, "engage:" + outlet)
    lock(db, f"engage-key:{actor}/{data.key}")
    if admin:
        require(
            db,
            actor,
            outlet,
            *(
                REVIEWERS
                if data.action in ("approve", "reject", "dismiss")
                else ("manager",)
            ),
            area="engagement",
        )
    payload: dict[str, Any] = {"staff": admin, "request": data.model_dump(mode="json")}
    previous = db.get(Event, (actor, data.key))
    if previous:
        check(previous.command == payload and previous.outlet == outlet)
        return EngagementView.model_validate(previous.snapshot)
    if isinstance(data, (Gift, Refill, Story, Consent, MemberChange, Attempt)) or (
        isinstance(data, ContentEdit) and not admin
    ):
        check(not admin, 403)
        row = member(db, outlet, actor, data)
    else:
        check(admin, 403)
        row = staff(db, outlet, actor, data)
    db.flush()
    view = EngagementView.model_validate(row)
    db.add(
        Event(
            actor=actor,
            key=data.key,
            outlet=outlet,
            target=row.id,
            command=payload,
            snapshot=view.model_dump(mode="json"),
            at=now(),
        )
    )
    record(db, actor, "engagement." + data.action, row.id, outlet, data.reason)
    return view
