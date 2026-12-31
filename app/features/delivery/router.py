from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.customers.service import owned
from app.features.governance import delivery as policies
from app.features.governance.schemas import Key
from app.features.governance.service import require
from app.features.identity.dependencies import User

from . import collection, planning, service, terms
from .schemas import (
    Configure,
    CustomerRequest,
    DeliveryOption,
    DispatchView,
    Fulfill,
    IssuedPass,
    PickupPass,
    Progress,
    Tracking,
    ZoneChoices,
)

router = APIRouter(tags=["delivery"])


@router.get("/collection-sites")
def sites(db: DB, user: User, outlet: Key) -> list[DeliveryOption]:
    return service.sites(db, outlet)


@router.post("/outlets/{outlet}/delivery/options")
def configure(db: DB, user: User, outlet: Key, data: Configure) -> DeliveryOption:
    return service.configure(db, user.id, outlet, data)


@router.get("/outlets/{outlet}/delivery/options")
def options(db: DB, user: User, outlet: Key) -> list[DeliveryOption]:
    return service.options(db, user.id, outlet)


@router.get("/outlets/{outlet}/delivery")
def queue(db: DB, user: User, outlet: Key) -> list[DispatchView]:
    return service.queue(db, user.id, outlet)


@router.get("/outlets/{outlet}/delivery/policy")
def policy(db: DB, user: User, outlet: Key) -> policies.Panel:
    require(db, user.id, outlet, "manager", area="delivery")
    return policies.panel(db, user.id, outlet)


@router.post("/outlets/{outlet}/delivery/policy")
def revise(
    db: DB, user: User, outlet: Key, data: policies.Proposal | policies.Approval
) -> policies.Revision:
    return terms.change(db, user.id, outlet, data)


@router.post("/outlets/{outlet}/delivery/{id}")
def advance(db: DB, user: User, outlet: Key, id: UUID, data: Fulfill) -> Progress:
    return service.advance(db, user.id, id, outlet, data)


@router.get("/deliveries")
def tracking(db: DB, user: User) -> list[Tracking]:
    return service.tracking(db, user.id)


@router.post("/orders/{id}/returns")
def returns(db: DB, user: User, id: UUID, data: CustomerRequest) -> Progress:
    return service.advance(db, user.id, id, None, data)


@router.get("/delivery-zones")
def zones(db: DB, user: User, outlet: Key, address_id: UUID) -> ZoneChoices:
    address = owned(db, user.id, address_id)
    return ZoneChoices(
        configured=planning.configured(db, outlet) or bool(policies.active(db, outlet)),
        choices=terms.choices(
            db, outlet, address.address, planning.zones(db, outlet, address.address)
        ),
    )


@router.post("/orders/{id}/pickup-pass")
def pickup_pass(db: DB, user: User, id: UUID, data: PickupPass) -> IssuedPass:
    return collection.issue(db, user.id, id, data)


@router.get("/local-pickup")
def local_pickup(db: DB, user: User, outlet: Key) -> bool:
    return planning.local_pickup(db, outlet)
