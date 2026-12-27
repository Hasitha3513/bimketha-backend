from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.inventory.commands import check, now

from .models import Entry

PUBLIC = {"review", "community_recipe", "page", "guide", "recipe", "course"}
STAFF = PUBLIC | {"job", "rule", "task", "template", "flag", "consent"}
PERSONAL = {
    "gift",
    "plan",
    "renewal",
    "certificate",
    "consent",
    "message",
    "review",
    "community_recipe",
    "flag",
}


def rows(
    db: Session,
    outlet: str,
    kinds: set[str],
    owner: UUID | None = None,
    state: str | None = None,
) -> list[Entry]:
    query = select(Entry).where(Entry.outlet == outlet, Entry.kind.in_(kinds))
    if owner:
        query = query.where(Entry.owner == owner)
    if state:
        query = query.where(Entry.state == state)
    return list(db.scalars(query.order_by(Entry.created.desc())))


def find(db: Session, outlet: str, kind: str, slot: str) -> Entry | None:
    return db.scalar(
        select(Entry).where(
            Entry.outlet == outlet, Entry.kind == kind, Entry.slot == slot
        )
    )


def get(db: Session, outlet: str, id: UUID, owner: UUID | None = None) -> Entry:
    row = db.get(Entry, id)
    if not row or row.outlet != outlet or (owner and row.owner != owner):
        raise HTTPException(404)
    return row


def create(
    db: Session,
    outlet: str,
    owner: UUID,
    kind: str,
    state: str,
    details: dict[str, Any],
    slot: str | None = None,
    parent: UUID | None = None,
) -> Entry:
    if slot:
        check(not find(db, outlet, kind, slot))
    row = Entry(
        outlet=outlet,
        owner=owner,
        kind=kind,
        state=state,
        details=details,
        slot=slot,
        parent=parent,
        created=now(),
    )
    db.add(row)
    db.flush()
    return row


def change(row: Entry, state: str, **values: Any) -> None:
    row.version += 1
    row.state = state
    row.details = row.details | values


def timeline(db: Session, outlet: str, owner: UUID) -> dict[UUID, list[dict[str, str]]]:
    """Member-visible changes only. Never expose a staff command or audience."""
    from .models import Event

    result: dict[UUID, list[dict[str, str]]] = {}
    events = db.scalars(
        select(Event)
        .join(Entry, Entry.id == Event.target)
        .where(
            Entry.outlet == outlet,
            Entry.owner == owner,
            Entry.kind.in_(("consent", "message")),
            Event.actor == owner,
            Event.outlet == outlet,
        )
        .order_by(Event.at.desc())
    )
    for event in events:
        result.setdefault(event.target, []).append(
            {
                "at": event.at.isoformat(),
                "state": event.snapshot["state"],
                "locale": event.snapshot["details"]["locale"],
            }
        )
    return result
