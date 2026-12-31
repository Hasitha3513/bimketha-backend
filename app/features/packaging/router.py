from fastapi import APIRouter

from app.db.session import DB
from app.features.governance import provenance
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User
from app.features.inventory.schemas import Code, Result

from . import service
from .schemas import BatchView, PackagingCommand, Passport, ScheduleBatch, SlotView

router = APIRouter(prefix="/outlets/{outlet}/packaging", tags=["packaging"])


@router.post("")
def packaging_command(
    db: DB, user: User, outlet: Key, data: PackagingCommand
) -> Result:
    return service.command(db, user.id, outlet, data)


@router.get("")
def packaging(db: DB, user: User, outlet: Key) -> list[BatchView]:
    return service.view(db, user.id, outlet)


public = APIRouter(tags=["passport"])


@public.get("/passport/{code}", response_model_exclude_none=True)
def passport(db: DB, code: Code) -> Passport:
    return service.passport(db, code)


@router.get("/schedule")
def slots(db: DB, user: User, outlet: Key) -> list[SlotView]:
    return service.slots(db, user.id, outlet)


@router.post("/schedule")
def schedule(db: DB, user: User, outlet: Key, data: ScheduleBatch) -> Result:
    return service.schedule(db, user.id, outlet, data)


@router.get("/requirements")
def requirements(db: DB, user: User, outlet: Key) -> provenance.Rules | None:
    service.require_packaging(db, user.id, outlet)
    active = provenance.active(db, outlet)
    return active.proposal.rules if active else None
