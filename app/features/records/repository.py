from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.inventory.commands import check, lock, now
from app.features.inventory.schemas import Command

from .models import Revision, WorkItem, WorkspaceRecord
from .schemas import RecordView, ReviewRecord, WorkView


def begin(
    db: Session,
    actor: UUID,
    outlet: str,
    action: str,
    data: Command,
    target: UUID | None = None,
) -> tuple[dict[str, Any], Revision | None]:
    lock(db, "records:" + outlet)
    lock(db, f"record-key:{actor}:{data.key}")
    cmd: dict[str, Any] = {
        "action": action,
        "outlet": outlet,
        "target": str(target),
        "data": data.model_dump(mode="json"),
    }
    if isinstance(data, ReviewRecord) and data.verification is None:
        cmd["data"].pop("verification")  # Preserve pre-verification retry payloads.
    old = db.get(Revision, (actor, data.key))
    check(not old or old.command == cmd)
    return cmd, old


def finish(
    db: Session, actor: UUID, cmd: dict[str, Any], view: RecordView | WorkView
) -> None:
    payload = cmd["data"]
    db.add(
        Revision(
            actor=actor,
            key=UUID(payload["key"]),
            target=view.id,
            version=view.version,
            at=now(),
            command=cmd,
            snapshot=view.model_dump(mode="json"),
        )
    )
    record(
        db, actor, "records." + cmd["action"], view.id, view.outlet, payload["reason"]
    )
    db.flush()


def item(db: Session, outlet: str, id: UUID) -> WorkItem:
    row = db.get(WorkItem, id)
    if not row or row.outlet != outlet:
        raise HTTPException(404)
    return row


def items(db: Session, outlet: str, owner: UUID | None = None) -> list[WorkItem]:
    query = select(WorkItem).where(WorkItem.outlet == outlet)
    if owner:
        query = query.where(WorkItem.maker == owner, WorkItem.kind == "ticket")
    return list(db.scalars(query.order_by(WorkItem.id)))


def records(db: Session, outlet: str, code: str | None = None) -> list[WorkspaceRecord]:
    stmt = select(WorkspaceRecord).where(WorkspaceRecord.outlet == outlet)
    if code:
        stmt = stmt.where(WorkspaceRecord.code == code)
    return list(db.scalars(stmt.order_by(WorkspaceRecord.due, WorkspaceRecord.id)))


def current(db: Session, id: UUID) -> WorkspaceRecord:
    row = db.get(WorkspaceRecord, id)
    if not row:
        raise HTTPException(404)
    return row
