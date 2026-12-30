from datetime import date

from fastapi import APIRouter, Query, Response

from app.db.session import DB
from app.features.governance.audit import record
from app.features.governance.schemas import Key
from app.features.governance.service import require
from app.features.identity.dependencies import User
from app.features.inventory.commands import REVIEWERS

from . import analytics, reporting, service
from . import repository as repo
from .schemas import (
    EngagementView,
    Locale,
    MemberCommand,
    Report,
    StaffCommand,
    StaffView,
)

router = APIRouter(prefix="/outlets/{outlet}/engagement", tags=["engagement"])


@router.get("/published")
def published(db: DB, outlet: Key, locale: Locale = "en") -> list[EngagementView]:
    return service.public(db, outlet, locale)


@router.get("/assistant")
def assistant(
    db: DB,
    outlet: Key,
    q: str = Query(min_length=1, max_length=100, pattern=r"\S"),
    locale: Locale = "en",
) -> list[EngagementView]:
    return service.assistant(db, outlet, locale, q)


@router.get("/mine")
def mine(db: DB, user: User, outlet: Key) -> list[EngagementView]:
    history = repo.timeline(db, outlet, user.id)
    result = []
    for row in repo.rows(db, outlet, repo.PERSONAL, user.id):
        view = EngagementView.model_validate(row)
        if row.id in history:
            view.details = {**view.details, "timeline": history[row.id]}
        result.append(view)
    return result


@router.post("/mine")
def member(db: DB, user: User, outlet: Key, data: MemberCommand) -> EngagementView:
    return service.command(db, outlet, user.id, data, False)


@router.get("/staff")
def desk(db: DB, user: User, outlet: Key) -> list[StaffView]:
    require(db, user.id, outlet, *REVIEWERS, area="engagement")
    return [StaffView.model_validate(r) for r in repo.rows(db, outlet, repo.STAFF)]


@router.post("/staff")
def staff(db: DB, user: User, outlet: Key, data: StaffCommand) -> EngagementView:
    return service.command(db, outlet, user.id, data, True)


@router.get("/report")
def report(db: DB, user: User, outlet: Key) -> Report:
    require(db, user.id, outlet, *REVIEWERS, area="engagement")
    return reporting.report(db, outlet)


@router.get("/period")
def period(
    db: DB,
    user: User,
    outlet: Key,
    start: date,
    end: date,
    area: analytics.Area = "all",
) -> list[analytics.Metric]:
    require(db, user.id, outlet, *REVIEWERS, area="engagement")
    return analytics.period(db, outlet, start, end, area)


@router.get(
    "/period.csv",
    response_class=Response,
    responses={200: {"content": {"text/csv": {}}}},
)
def export(
    db: DB,
    user: User,
    outlet: Key,
    start: date,
    end: date,
    area: analytics.Area = "all",
) -> Response:
    require(db, user.id, outlet, "manager", area="exports")
    require(db, user.id, outlet, "manager", area="engagement")
    rows = analytics.period(db, outlet, start, end, area)
    record(db, user.id, "engagement.export", user.id, outlet, f"{start}/{end}/{area}")
    return Response(
        analytics.export(outlet, start, end, rows),
        media_type="text/csv",
        headers={
            "Cache-Control": "no-store",
            "Content-Disposition": "attachment; filename=period.csv",
        },
    )
