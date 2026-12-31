from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import reconciliation, rewards, service
from .schemas import PartnerCommand, PartnerDesk, PartnerRequest, Storefront

router = APIRouter(tags=["partners"])


@router.get("/storefronts/{code}")
def storefront(db: DB, code: UUID) -> Storefront:
    return rewards.store(db, code)


@router.get("/partners")
def own(db: DB, user: User, outlet: Key) -> PartnerDesk:
    return service.desk(db, user.id, outlet, False)


@router.get("/outlets/{outlet}/partners")
def staff(db: DB, user: User, outlet: Key) -> PartnerDesk:
    return service.desk(db, user.id, outlet, True)


@router.post("/outlets/{outlet}/partners")
def command(db: DB, user: User, outlet: Key, data: PartnerCommand) -> PartnerRequest:
    return service.command(db, user.id, outlet, data)


@router.get("/outlets/{outlet}/settlement-review")
def review(db: DB, user: User, outlet: Key) -> reconciliation.Desk:
    return reconciliation.desk(db, user.id, outlet)


@router.post("/outlets/{outlet}/settlement-review")
def act(
    db: DB,
    user: User,
    outlet: Key,
    data: reconciliation.Count | reconciliation.Decision,
) -> reconciliation.Desk:
    return reconciliation.execute(db, user.id, outlet, data)
