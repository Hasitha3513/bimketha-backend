from datetime import date
from uuid import UUID

from sqlalchemy.orm import Session

from app.features.inventory.commands import check
from app.features.partners.models import Agreement
from app.features.partners.repository import enabled

from . import repository as repo
from .models import Case, Journal
from .schemas import Correct, MergeLead, Restore, Save, Transition, Undo


def settings(
    db: Session, outlet: str, actor: UUID, data: Save | Restore | Undo
) -> Case:
    row = repo.find(db, outlet, "settings", str(actor))
    check(data.version == (row.version if row else 0))
    if isinstance(data, Save):
        values = data.values.model_dump()
    elif isinstance(data, Restore):
        snapshot = db.get(Journal, (actor, data.checkpoint))
        check(
            snapshot
            and snapshot.outlet == outlet
            and snapshot.result["kind"] == "settings"
            and snapshot.result["details"]["values"] == data.values.model_dump()
        )
        values = data.values.model_dump()
    else:
        check(row and row.details.get("previous"))
        assert row
        values = row.details["previous"]
    details = {
        "values": values,
        "checkpoint": str(data.key),
        "previous": row.details["values"]
        if row and isinstance(data, Restore)
        else None,
    }
    if not row:
        return repo.create(db, outlet, actor, "settings", "saved", details, str(actor))
    row.version += 1
    row.details = details
    return row


def normalized(row: Case) -> str:
    return " ".join(row.details["name"].casefold().split())


def issues(db: Session, rows: list[Case]) -> dict[UUID, str]:
    seen: set[tuple[UUID, str]] = set()
    result = {}
    for r in rows:
        if r.state != "active":
            continue
        if r.kind == "document":
            link = r.details.get("link")
            a = db.get(Agreement, UUID(link)) if link else None
            if (
                not a
                or a.outlet != r.outlet
                or a.owner != r.maker
                or not enabled(db, a)
            ):
                result[r.id] = "Broken agreement"
        if r.kind == "lead":
            name = normalized(r)
            try:
                due = date.fromisoformat(r.details["due"])
                if not name or due.isoformat() != r.details["due"]:
                    raise ValueError
            except ValueError:
                result[r.id] = "Missing name or invalid date"
                continue
            if (r.maker, name) in seen:
                result[r.id] = "Duplicate lead"
            seen.add((r.maker, name))
    return result


def repair(db: Session, row: Case, data: Correct | MergeLead | Transition) -> None:
    issue = issues(db, repo.cases(db, row.outlet, row.maker)).get(row.id)
    check(row.state == "active")
    if isinstance(data, Correct):
        check(issue == "Missing name or invalid date")
        row.details = {**row.details, "name": data.name, "due": data.due.isoformat()}
    elif isinstance(data, MergeLead):
        other = repo.get(db, row.outlet, data.into, data.into_version)
        check(
            issue == "Duplicate lead"
            and other.id != row.id
            and other.maker == row.maker
            and other.kind == "lead"
            and other.state == "active"
            and normalized(other) == normalized(row)
            and other.created < row.created
        )
        check(other.id not in issues(db, [other]))
        row.details = {**row.details, "into": str(other.id)}
        row.state = "merged"
    elif data.action == "archive":
        check(issue == "Broken agreement")
        row.state = "archived"
    else:
        check(data.action == "dismiss" and row.kind == "lead" and not issue)
        row.details = {**row.details, "dismissed": True}
    row.version += 1
