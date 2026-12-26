from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.identity.dependencies import User

from . import service
from .schemas import Cancel, Checkout, CustomerOrderView, QuoteView, RequestQuote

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
