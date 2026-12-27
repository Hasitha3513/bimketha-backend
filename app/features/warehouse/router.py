from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User
from app.features.inventory.schemas import Result

from . import service
from .schemas import Relocate, WarehouseCommand, WarehouseView

router = APIRouter(prefix="/outlets/{outlet}/warehouse", tags=["warehouse"])


@router.post("")
def warehouse_command(
    db: DB, user: User, outlet: Key, data: WarehouseCommand
) -> Result:
    return service.command(db, user.id, outlet, data)


@router.get("")
def warehouse(db: DB, user: User, outlet: Key) -> WarehouseView:
    return service.view(db, user.id, outlet)


@router.post("/relocate")
def relocate(db: DB, user: User, outlet: Key, data: Relocate) -> Result:
    return service.relocate(db, user.id, outlet, data)
