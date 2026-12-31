from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import (
    bonuses,
    payout_review,
    payout_view,
    reconciliation,
    rewards,
    royalties,
    service,
    wholesale,
)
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


@router.get("/outlets/{outlet}/payout-review")
def payments(db: DB, user: User, outlet: Key) -> payout_view.Desk:
    return payout_review.desk(db, user.id, outlet)


@router.post("/outlets/{outlet}/payout-review")
def payment(
    db: DB,
    user: User,
    outlet: Key,
    data: payout_view.Payee | payout_view.Control | payout_view.Transfer,
) -> payout_view.Desk:
    return payout_review.execute(db, user.id, outlet, data)


@router.get("/outlets/{outlet}/royalty-review")
def royalty_review(db: DB, user: User, outlet: Key) -> royalties.Desk:
    return royalties.desk(db, user.id, outlet)


@router.post("/outlets/{outlet}/royalty-review")
def royalty_action(
    db: DB, user: User, outlet: Key, data: royalties.Draft | royalties.Decide
) -> royalties.Desk:
    return royalties.execute(db, user.id, outlet, data)


@router.get("/outlets/{outlet}/bonus-review")
def bonus_review(db: DB, user: User, outlet: Key) -> bonuses.Desk:
    return bonuses.desk(db, user.id, outlet)


@router.post("/outlets/{outlet}/bonus-review")
def bonus_action(
    db: DB, user: User, outlet: Key, data: bonuses.Draft | bonuses.Decide
) -> bonuses.Desk:
    return bonuses.execute(db, user.id, outlet, data)


@router.get("/outlets/{outlet}/wholesale-review")
def wholesale_desk(db: DB, user: User, outlet: Key) -> list[wholesale.Desk]:
    return wholesale.workspace(db, user.id, outlet)


@router.post("/outlets/{outlet}/wholesale-review")
def wholesale_review(
    db: DB, user: User, outlet: Key, data: wholesale.Request | wholesale.Review
) -> PartnerRequest:
    return wholesale.review(db, user.id, outlet, data)
