from datetime import date
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Response

from app.db.session import DB
from app.features.governance.audit import record
from app.features.governance.schemas import Key
from app.features.governance.service import require
from app.features.identity.dependencies import User
from app.features.inventory.commands import REVIEWERS

from . import (
    evidence,
    observations,
    operations,
    people,
    periods,
    policy,
    quotations,
    scenarios,
    service,
)
from . import repository as repo
from .references import choices
from .schemas import (
    BuyerQuote,
    EditRecord,
    EvidenceLookup,
    History,
    PeriodLine,
    PreviewResult,
    RecordView,
    ReviewRecord,
    SaveRecord,
    ScenarioInput,
    ScenarioPreview,
    Source,
    Ticket,
    Versioned,
    WorkCommand,
    WorksheetPreview,
    WorkspaceSpec,
    WorkView,
)
from .sources import sources

router = APIRouter(tags=["records"])


@router.get("/outlets/{outlet}/workspaces")
def directory(db: DB, user: User, outlet: Key) -> list[WorkspaceSpec]:
    require(db, user.id, outlet, *REVIEWERS, area="records")
    return [
        WorkspaceSpec.model_validate(policy.spec(code)) for code in policy.DIRECTORY
    ]


@router.get("/outlets/{outlet}/workspaces/{code}/sources")
def lookup(db: DB, user: User, outlet: Key, code: Key) -> list[Source]:
    require(db, user.id, outlet, *REVIEWERS, area="records")
    metadata = policy.spec(code)
    if metadata["terms"] or metadata["assumptions"]:
        require(db, user.id, outlet, "manager", area="records")
        return scenarios.choices(db, outlet, code)
    if metadata["registry"]:
        require(db, user.id, outlet, "manager", area="records")
        return evidence.choices(db, outlet, code, user.id)
    if policy.spec(code)["assistance"]:
        require(db, user.id, outlet, "manager", area="records")
    if policy.spec(code)["reference"]:
        require(db, user.id, outlet, "manager", area="records")
        return choices(db, outlet, code)
    return sources(db, outlet, code)


@router.post("/outlets/{outlet}/workspaces/{code}/observation")
def observation(
    db: DB, user: User, outlet: Key, code: Key, data: observations.Query
) -> observations.Result:
    require(db, user.id, outlet, "manager", area="records")
    return observations.lookup(db, outlet, code, data)


@router.post("/outlets/{outlet}/workspaces/{code}/scenario")
def scenario(
    db: DB, user: User, outlet: Key, code: Key, data: ScenarioInput
) -> ScenarioPreview:
    require(db, user.id, outlet, "manager", area="records")
    policy.spec(code)
    bound, result = scenarios.calculate(
        db, outlet, code, data.fields, data.source, preview=True
    )
    return ScenarioPreview(
        source=bound,
        allowed=result["allowed"],
        summary=result["summary"],
        policy_version=result["policy_version"],
        verified_fields=sorted(bound.fields),
        supplied_fields=sorted(data.fields.keys() - bound.fields.keys()),
    )


@router.post("/outlets/{outlet}/workspaces/{code}/evidence")
def find_evidence(
    db: DB, user: User, outlet: Key, code: Key, data: EvidenceLookup
) -> list[Source]:
    require(db, user.id, outlet, "manager", area="records")
    policy.spec(code)
    return evidence.choices(db, outlet, code, user.id, data.reference)


@router.get("/outlets/{outlet}/workspaces/{code}/period")
def period_report(
    db: DB, user: User, outlet: Key, code: Key, start: date, end: date
) -> list[PeriodLine]:
    require(db, user.id, outlet, "manager", area="records")
    return periods.lines(db, outlet, code, start, end)


@router.post("/outlets/{outlet}/workspaces/{code}/preview")
def worksheet_preview(
    db: DB, user: User, outlet: Key, code: Key, data: WorksheetPreview
) -> PreviewResult:
    require(db, user.id, outlet, "manager", area="records")
    return service.preview(db, outlet, code, data, user.id)


@router.get("/outlets/{outlet}/records")
def rows(db: DB, user: User, outlet: Key, code: Key | None = None) -> list[RecordView]:
    grant = require(db, user.id, outlet, *REVIEWERS, area="records")
    return [
        RecordView.model_validate(r)
        for r in repo.records(db, outlet, code)
        if service.can_read(r, user.id, grant.role)
    ]


@router.get(
    "/outlets/{outlet}/records.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def export(db: DB, user: User, outlet: Key, code: Key | None = None) -> Response:
    require(db, user.id, outlet, "manager", area="exports")
    require(db, user.id, outlet, "manager", area="records")
    record(db, user.id, "records.export", user.id, outlet, code or "all")
    return Response(
        service.export(
            [
                r
                for r in repo.records(db, outlet, code)
                if service.can_read(r, user.id, "manager")
            ]
        ),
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


@router.post("/records/{id}/corrections/{decision}")
def correct(
    db: DB,
    user: User,
    id: UUID,
    decision: Literal[
        "request_reverse",
        "approve_reverse",
        "deny_reverse",
        "cancel_reverse",
        "reverse",
    ],
    data: Versioned,
) -> RecordView:
    return service.command(db, user.id, decision, data, id=id)


@router.post("/records/{id}/{transition}")
def transition(
    db: DB,
    user: User,
    id: UUID,
    transition: Literal["submit", "archive", "restore", "withdraw", "execute"],
    data: Versioned,
) -> RecordView:
    return service.command(db, user.id, transition, data, id=id)


@router.get("/outlets/{outlet}/operations")
def items(db: DB, user: User, outlet: Key) -> list[WorkView]:
    return people.visible(db, outlet, user.id)


@router.post("/outlets/{outlet}/operations")
def command(db: DB, user: User, outlet: Key, data: WorkCommand) -> WorkView:
    return operations.command(db, outlet, user.id, data)


@router.get("/outlets/{outlet}/tickets")
def tickets(db: DB, user: User, outlet: Key) -> list[WorkView]:
    return [WorkView.model_validate(r) for r in repo.items(db, outlet, user.id)]


@router.post("/outlets/{outlet}/tickets")
def ticket(db: DB, user: User, outlet: Key, data: Ticket) -> WorkView:
    return operations.command(db, outlet, user.id, data)


@router.get("/outlets/{outlet}/workforce/mine")
def employee_file(db: DB, user: User, outlet: Key) -> list[WorkView]:
    return people.visible(db, outlet, user.id, True)


@router.get(
    "/outlets/{outlet}/workforce.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def staff_export(db: DB, user: User, outlet: Key) -> Response:
    content = people.export(db, outlet, user.id)
    record(db, user.id, "records.workforce_export", user.id, outlet)
    return Response(
        content,
        media_type="text/csv",
        headers={
            "Content-Disposition": "attachment; filename=workforce.csv",
            "Cache-Control": "no-store",
        },
    )


@router.get("/outlets/{outlet}/quotations")
def my_quotes(db: DB, user: User, outlet: Key) -> list[BuyerQuote]:
    return quotations.inbox(db, outlet, user.id)


@router.post("/outlets/{outlet}/quotations/{item}/receive")
def receive_quote(
    db: DB, user: User, outlet: Key, item: UUID, data: Versioned
) -> BuyerQuote:
    return quotations.receive(db, outlet, user.id, item, data)
