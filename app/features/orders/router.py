from uuid import UUID

from fastapi import APIRouter, Query

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import notifications, service
from .schemas import (
    Cancel,
    Checkout,
    CustomerOrderView,
    FailedNotice,
    OrderNotice,
    QuoteView,
    RequestQuote,
    RetryNotice,
    RetryReceipt,
)

router = APIRouter(tags=["orders"])


@router.post("/quotes")
def quote(db: DB, user: User, data: RequestQuote) -> QuoteView:
    return service.quote(db, user.id, data)


@router.post("/orders", status_code=201)
def checkout(db: DB, user: User, data: Checkout) -> CustomerOrderView:
    return service.checkout(db, user.id, data)


@router.get("/orders")
def history(db: DB, user: User) -> list[CustomerOrderView]:
    return service.history(db, user.id)


@router.get("/orders/{id}")
def detail(db: DB, user: User, id: UUID) -> CustomerOrderView:
    return service.detail(db, user.id, id)


@router.post("/orders/{id}/cancel")
def cancel(db: DB, user: User, id: UUID, data: Cancel) -> CustomerOrderView:
    return service.cancel(db, user.id, id, data)


NOTICES = "/outlets/{outlet}/order-notices"


@router.get(NOTICES)
def inbox(
    db: DB, user: User, outlet: Key, page: int = Query(0, ge=0, le=1000000)
) -> list[OrderNotice]:
    return notifications.inbox(db, user.id, outlet, page)


@router.post(NOTICES + "/{event}/read")
def read_notice(db: DB, user: User, outlet: Key, event: UUID) -> OrderNotice:
    return notifications.mark_read(db, user.id, outlet, event)


@router.get(NOTICES + "/failed")
def failed_notices(
    db: DB, user: User, outlet: Key, page: int = Query(0, ge=0, le=1000000)
) -> list[FailedNotice]:
    return notifications.failures(db, user.id, outlet, page)


@router.post(NOTICES + "/{event}/retry")
def retry_notice(
    db: DB, user: User, outlet: Key, event: UUID, data: RetryNotice
) -> RetryReceipt:
    return notifications.retry(db, user.id, outlet, event, data)
