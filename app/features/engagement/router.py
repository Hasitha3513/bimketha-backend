from fastapi import APIRouter, Query

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.governance.service import require
from app.features.identity.dependencies import User
from app.features.inventory.commands import REVIEWERS

from . import reporting, service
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
    return [
        EngagementView.model_validate(r)
        for r in repo.rows(db, outlet, repo.PERSONAL, user.id)
    ]


@router.post("/mine")
def member(db: DB, user: User, outlet: Key, data: MemberCommand) -> EngagementView:
    return service.command(db, outlet, user.id, data, False)


@router.get("/staff")
def desk(db: DB, user: User, outlet: Key) -> list[StaffView]:
    require(db, user.id, outlet, *REVIEWERS)
    return [StaffView.model_validate(r) for r in repo.rows(db, outlet, repo.STAFF)]


@router.post("/staff")
def staff(db: DB, user: User, outlet: Key, data: StaffCommand) -> EngagementView:
    return service.command(db, outlet, user.id, data, True)


@router.get("/report")
def report(db: DB, user: User, outlet: Key) -> Report:
    require(db, user.id, outlet, *REVIEWERS)
    return reporting.report(db, outlet)
