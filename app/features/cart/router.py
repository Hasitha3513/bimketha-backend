from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import service
from .schemas import CartView, Guest, SetLine

router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("")
def cart(db: DB, user: User, outlet: Key) -> CartView:
    return service.read(db, user.id, outlet)


@router.post("/line")
def set_line(db: DB, user: User, data: SetLine) -> CartView:
    return service.set_line(db, user.id, data)


@router.post("/merge")
def merge(db: DB, user: User, data: Guest) -> CartView:
    return service.merge(db, user.id, data)
