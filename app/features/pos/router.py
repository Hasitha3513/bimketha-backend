from fastapi import APIRouter, HTTPException

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import sales, service, wallet
from .schemas import (
    Bill,
    CreditLine,
    CreditRequest,
    Lookup,
    SyncBatch,
    SyncResult,
    TillCommand,
    TillMemberView,
    TillResult,
    TillView,
    Wallet,
)

router = APIRouter(tags=["pos"])


@router.get("/outlets/{outlet}/pos")
def register(db: DB, user: User, outlet: Key) -> TillView:
    return service.read(db, user.id, outlet)


@router.post("/outlets/{outlet}/pos")
def operate(db: DB, user: User, outlet: Key, data: TillCommand) -> TillResult:
    return service.command(db, user.id, outlet, data)


@router.post("/outlets/{outlet}/pos/receipts")
def charge(db: DB, user: User, outlet: Key, data: Bill) -> SyncResult:
    result = sales.intake(db, user.id, outlet, data, False)
    if result.status == "rejected":
        raise HTTPException(409)
    return result


@router.post("/pos/receipts/sync")
def sync(db: DB, user: User, data: SyncBatch) -> list[SyncResult]:
    results = []
    for bill in data.receipts:
        try:
            results.append(sales.intake(db, user.id, data.outlet, bill, True))
        except HTTPException as exc:
            if exc.status_code not in (403, 404):
                raise
            results.append(
                SyncResult(
                    client_id=bill.client_id,
                    status="rejected",
                    reason="unauthorized_shift",
                )
            )
    return results


@router.post("/outlets/{outlet}/pos/member")
def member(db: DB, user: User, outlet: Key, data: Lookup) -> TillMemberView:
    return service.lookup(db, user.id, outlet, data)


@router.get("/outlets/{outlet}/pos/credit")
def credit(db: DB, user: User, outlet: Key) -> Wallet:
    return wallet.read(db, outlet, user.id)


@router.post("/outlets/{outlet}/pos/credit")
def authorize_credit(
    db: DB, user: User, outlet: Key, data: CreditRequest
) -> CreditLine:
    return wallet.authorize(db, outlet, user.id, data)
