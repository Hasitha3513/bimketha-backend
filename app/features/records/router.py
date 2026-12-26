from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response

from app.db.session import DB
from app.features.governance.audit import record
from app.features.governance.schemas import Key
from app.features.governance.service import require
from app.features.identity.dependencies import User
from app.features.inventory.commands import REVIEWERS

from . import operations, policy, service
from . import repository as repo
from .schemas import (
    EditRecord,
    History,
    RecordView,
    ReviewRecord,
    SaveRecord,
    Source,
    Ticket,
    Versioned,
    WorkCommand,
    WorkspaceSpec,
    WorkView,
)
from .sources import sources

router = APIRouter(tags=["records"])


@router.get("/outlets/{outlet}/workspaces")
def directory(db: DB, user: User, outlet: Key) -> list[WorkspaceSpec]:
    require(db, user.id, outlet, *REVIEWERS)
    return [
        WorkspaceSpec.model_validate(policy.spec(code)) for code in policy.DIRECTORY
    ]


@router.get("/outlets/{outlet}/workspaces/{code}/sources")
def lookup(db: DB, user: User, outlet: Key, code: Key) -> list[Source]:
    require(db, user.id, outlet, *REVIEWERS)
    return sources(db, outlet, code)


@router.get("/outlets/{outlet}/records")
def rows(db: DB, user: User, outlet: Key, code: Key | None = None) -> list[RecordView]:
    require(db, user.id, outlet, *REVIEWERS)
    return [RecordView.model_validate(r) for r in repo.records(db, outlet, code)]


@router.get(
    "/outlets/{outlet}/records.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def export(db: DB, user: User, outlet: Key, code: Key | None = None) -> Response:
    require(db, user.id, outlet, "manager")
    record(db, user.id, "records.export", user.id, outlet, code or "all")
    return Response(
        service.export(repo.records(db, outlet, code)),
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=records.csv",
            "Cache-Control": "no-store",
        },
    )


@router.post("/outlets/{outlet}/records")
def save(db: DB, user: User, outlet: Key, data: SaveRecord) -> RecordView:
    return service.command(db, user.id, "save", data, outlet)


@router.get("/records/{id}/history")
def history(db: DB, user: User, id: UUID) -> list[History]:
    return service.history(db, user.id, id)


@router.post("/records/{id}/edit")
def edit(db: DB, user: User, id: UUID, data: EditRecord) -> RecordView:
    return service.command(db, user.id, "edit", data, id=id)


@router.post("/records/{id}/review")
def review(db: DB, user: User, id: UUID, data: ReviewRecord) -> RecordView:
    return service.command(db, user.id, "review", data, id=id)


@router.post("/records/{id}/apply")
def apply(db: DB, user: User, id: UUID, data: Versioned) -> RecordView:
    return service.command(db, user.id, "apply", data, id=id)


@router.post("/records/{id}/{transition}")
def transition(
    db: DB,
    user: User,
    id: UUID,
    transition: Literal["submit", "archive", "restore", "withdraw"],
    data: Versioned,
) -> RecordView:
    return service.command(db, user.id, transition, data, id=id)


@router.get("/outlets/{outlet}/operations")
def items(db: DB, user: User, outlet: Key) -> list[WorkView]:
    require(db, user.id, outlet, *REVIEWERS)
    return [WorkView.model_validate(r) for r in repo.items(db, outlet)]


@router.post("/outlets/{outlet}/operations")
def command(db: DB, user: User, outlet: Key, data: WorkCommand) -> WorkView:
    return operations.command(db, outlet, user.id, data)


@router.get("/outlets/{outlet}/tickets")
def tickets(db: DB, user: User, outlet: Key) -> list[WorkView]:
    return [WorkView.model_validate(r) for r in repo.items(db, outlet, user.id)]


@router.post("/outlets/{outlet}/tickets")
def ticket(db: DB, user: User, outlet: Key, data: Ticket) -> WorkView:
    return operations.command(db, outlet, user.id, data)
