from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import service
from .schemas import InventoryView, Result, StockCommand

router = APIRouter(prefix="/outlets/{outlet}/inventory", tags=["inventory"])


@router.post("")
def inventory_command(db: DB, user: User, outlet: Key, data: StockCommand) -> Result:
    return service.command(db, user.id, outlet, data)


@router.get("")
def inventory(db: DB, user: User, outlet: Key) -> InventoryView:
    return service.view(db, user.id, outlet)
