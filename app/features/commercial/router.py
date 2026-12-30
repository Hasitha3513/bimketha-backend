from datetime import date
from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.governance.service import require
from app.features.identity.dependencies import User
from app.features.inventory.commands import check

from . import service
from .domain import evaluate
from .schemas import (
    Calculation,
    CommercialCommand,
    CommercialEvent,
    CommercialSample,
    CommercialStatement,
    Decision,
    PolicyDesk,
    Trial,
)

router = APIRouter(
    prefix="/outlets/{outlet}/commercial/{decision}", tags=["commercial"]
)


@router.get("")
def commercial_history(
    db: DB, user: User, outlet: Key, decision: Decision, as_of: date | None = None
) -> PolicyDesk:
    return service.desk(db, user.id, outlet, decision, as_of)


@router.post("")
def commercial_command(
    db: DB, user: User, outlet: Key, decision: Decision, data: CommercialCommand
) -> CommercialEvent:
    return service.command(db, user.id, outlet, decision, data)


@router.post("/preview")
def commercial_trial(
    db: DB, user: User, outlet: Key, decision: Decision, data: Trial
) -> Calculation:
    require(db, user.id, outlet, *service.STAFF, area="commercial")
    check(data.plan.decision == decision, 422)
    service.assignment(db, outlet, data.plan)
    return evaluate(data.plan, data.sample)


@router.post("/{target}/adjustment")
def commercial_adjustment(
    db: DB,
    user: User,
    outlet: Key,
    decision: Decision,
    target: UUID,
    data: CommercialSample,
) -> Calculation:
    return service.adjustment(db, user.id, outlet, decision, target, data)


@router.get("/mine")
def partner_previews(
    db: DB, user: User, outlet: Key, decision: Decision
) -> list[CommercialStatement]:
    return service.statements(db, user.id, outlet, decision)
