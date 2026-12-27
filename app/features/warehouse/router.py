from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User
from app.features.inventory.schemas import Result

from . import desk, service
from .schemas import DeskCommand, DeskView, Relocate, WarehouseCommand, WarehouseView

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


@router.get("/desk")
def desk_view(db: DB, user: User, outlet: Key) -> DeskView:
    return desk.view(db, user.id, outlet)


@router.post("/desk")
def desk_command(db: DB, user: User, outlet: Key, data: DeskCommand) -> Result:
    return desk.command(db, user.id, outlet, data)
