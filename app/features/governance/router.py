from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.identity.dependencies import User

from . import service
from .schemas import Assignment, Delegation, Draft, Event, Key, Reason, Revision, Staff

router = APIRouter(prefix="/outlets/{outlet}", tags=["governance"])


@router.get("/staff")
def team(db: DB, user: User, outlet: Key) -> list[Staff]:
    return service.team(db, user.id, outlet)


@router.post("/staff", status_code=201)
def assign(db: DB, user: User, outlet: Key, data: Assignment) -> Staff:
    return service.assign(db, user.id, outlet, data)


@router.post("/staff/{grant_id}/revoke", status_code=204)
def revoke(db: DB, user: User, outlet: Key, grant_id: UUID, data: Reason) -> None:
    service.revoke(db, user.id, outlet, grant_id, data.reason)


@router.get("/policies/{key}")
def history(db: DB, user: User, outlet: Key, key: Key) -> list[Revision]:
    return service.history(db, user.id, outlet, key)


@router.post("/policies/{key}", status_code=201)
def draft(db: DB, user: User, outlet: Key, key: Key, data: Draft) -> Revision:
    return service.draft(db, user.id, outlet, key, data)


@router.post("/policies/{key}/{revision}/delegate")
def delegate(
    db: DB, user: User, outlet: Key, key: Key, revision: UUID, data: Delegation
) -> Revision:
    return service.delegate(db, user.id, outlet, key, revision, data)


@router.post("/policies/{key}/{revision}/approve")
def approve(
    db: DB, user: User, outlet: Key, key: Key, revision: UUID, data: Reason
) -> Revision:
    return service.approve(db, user.id, outlet, key, revision, data.reason)


@router.get("/audit")
def audit(db: DB, user: User, outlet: Key) -> list[Event]:
    return service.events(db, user.id, outlet)
