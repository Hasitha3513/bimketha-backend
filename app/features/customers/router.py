from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.catalog.schemas import Locale
from app.features.governance.schemas import Key
from app.features.identity.dependencies import User

from . import interests, members, service
from .member_schemas import (
    Interest,
    InterestsView,
    MemberCommand,
    MemberPreferences,
    MemberReceipt,
    MemberView,
)
from .schemas import AddressView, Bookmark, EditAddress, NewAddress

router = APIRouter(tags=["customers"])


@router.get("/addresses")
def addresses(db: DB, user: User) -> list[AddressView]:
    return service.addresses(db, user.id)


@router.post("/addresses")
def create_address(db: DB, user: User, data: NewAddress) -> AddressView:
    return service.create(db, user.id, data)


@router.patch("/addresses/{id}")
def edit_address(db: DB, user: User, id: UUID, data: EditAddress) -> AddressView:
    return service.change(db, user.id, id, data.version, data)


@router.delete("/addresses/{id}", status_code=204)
def delete_address(db: DB, user: User, id: UUID, version: int) -> None:
    service.change(db, user.id, id, version, None)


@router.get("/saved")
def saved(db: DB, user: User, outlet: Key) -> list[Bookmark]:
    return service.saved(db, user.id, outlet)


@router.post("/saved")
def save(db: DB, user: User, data: Bookmark) -> list[Bookmark]:
    return service.bookmark(db, user.id, data)


@router.get("/outlets/{outlet}/membership")
def membership(db: DB, user: User, outlet: Key, staff: bool = False) -> MemberView:
    return members.statement(db, outlet, user.id, staff)


@router.post("/outlets/{outlet}/membership")
def benefit(db: DB, user: User, outlet: Key, data: MemberCommand) -> MemberReceipt:
    return members.execute(db, outlet, user.id, data)


@router.get("/outlets/{outlet}/interests")
def interests_view(
    db: DB, user: User, outlet: Key, locale: Locale = "en"
) -> InterestsView:
    return interests.settings(db, outlet, user.id, locale)


@router.post("/outlets/{outlet}/interests")
def change_interests(
    db: DB,
    user: User,
    outlet: Key,
    data: MemberPreferences | Interest,
    locale: Locale = "en",
) -> InterestsView:
    return interests.settings(db, outlet, user.id, locale, data)
