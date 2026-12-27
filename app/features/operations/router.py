from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import service
from .schemas import Desk, Operation, OperationView

router = APIRouter(tags=["operations"])


@router.get("/outlets/{outlet}/controls")
def controls(db: DB, user: User, outlet: Key, staff: bool = False) -> Desk:
    return service.read(db, outlet, user.id, staff)


@router.post("/outlets/{outlet}/controls")
def execute(db: DB, user: User, outlet: Key, data: Operation) -> OperationView:
    return service.command(db, outlet, user.id, data)


@router.get("/storefronts/{code}/spotlight")
def spotlight(db: DB, code: UUID) -> dict[str, str]:
    return service.featured(db, code)
