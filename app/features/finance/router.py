from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key, Reason
from app.features.identity.dependencies import User

from . import service
from .schemas import Books, CaseView, CashCount, CountView

router = APIRouter(prefix="/outlets/{outlet}/finance", tags=["finance"])


@router.get("")
def books(db: DB, user: User, outlet: Key) -> Books:
    return service.books(db, user.id, outlet)


@router.post("/cash")
def count(db: DB, user: User, outlet: Key, data: CashCount) -> CountView:
    return service.count(db, user.id, outlet, data)


@router.post("/cases/{id}/resolve")
def resolve(db: DB, user: User, outlet: Key, id: UUID, data: Reason) -> CaseView:
    return service.resolve(db, user.id, outlet, id, data.reason)
