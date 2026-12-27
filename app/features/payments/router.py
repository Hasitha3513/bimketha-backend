from uuid import UUID

from fastapi import APIRouter, Depends

from app.db.session import DB
from app.features.finance.schemas import InvoiceView
from app.features.finance.service import invoice
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import service
from .sandbox import simulate as simulated_event
from .sandbox import verify
from .schemas import (
    EventView,
    Intent,
    PaymentView,
    ProviderEvent,
    Receipt,
    RefundRequest,
    RefundView,
    Review,
)

router = APIRouter(tags=["payments"])
provider = APIRouter(tags=["sandbox"])


@provider.post("/payments/callback", dependencies=[Depends(verify)])
def callback(db: DB, data: ProviderEvent) -> Receipt:
    return service.callback(db, data)


@router.post("/payments", status_code=201)
def start(db: DB, user: User, data: Intent) -> PaymentView:
    return service.start(db, user.id, data)


@router.get("/payments")
def history(db: DB, user: User) -> list[PaymentView]:
    return service.history(db, user.id)


@router.post("/payments/{id}/simulate")
def simulate(db: DB, user: User, id: UUID) -> Receipt:
    return service.simulation(db, user.id, id)


@router.post("/payments/{id}/decline")
def decline(db: DB, user: User, id: UUID) -> Receipt:
    return service.callback(db, simulated_event(service.own(db, user.id, id), "failed"))


@router.get("/payments/{id}/invoice")
def receipt(db: DB, user: User, id: UUID) -> InvoiceView:
    return invoice(db, service.own(db, user.id, id).id)


@router.post("/payments/{id}/refunds")
def refund(db: DB, user: User, id: UUID, data: RefundRequest) -> RefundView:
    return service.refund(db, user.id, id, data)


@router.get("/outlets/{outlet}/payments")
def queue(db: DB, user: User, outlet: Key) -> list[PaymentView]:
    return service.history(db, user.id, outlet)


@router.post("/outlets/{outlet}/payments/{id}/review")
def review(db: DB, user: User, outlet: Key, id: UUID, data: Review) -> PaymentView:
    return service.review(db, user.id, outlet, id, data)


@router.get("/outlets/{outlet}/payments/events")
def events(db: DB, user: User, outlet: Key) -> list[EventView]:
    return service.events(db, user.id, outlet)
