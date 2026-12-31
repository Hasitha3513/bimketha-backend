from uuid import UUID

from fastapi import APIRouter

from app.db.session import DB
from app.features.identity.dependencies import User

from . import (
    bonus,
    boundaries,
    collection,
    loyalty,
    payout,
    provenance,
    referral,
    refunds,
    roles,
    royalty,
    service,
    settlement,
    tax,
    wholesale,
)
from .schemas import (
    Assignment,
    Delegation,
    Draft,
    Elevation,
    Event,
    Key,
    Reason,
    Revision,
    RoleChange,
    RoleDecision,
    RolePanel,
    ScopeChange,
    Staff,
    Switch,
)

router = APIRouter(prefix="/outlets/{outlet}", tags=["governance"])


@router.get("/staff")
def team(db: DB, user: User, outlet: Key) -> list[Staff]:
    return service.team(db, user.id, outlet)


@router.post("/staff", status_code=201)
def assign(db: DB, user: User, outlet: Key, data: Assignment) -> Staff:
    return service.assign(db, user.id, outlet, data)


@router.post("/staff/{grant_id}/revoke", status_code=204)
def revoke(db: DB, user: User, outlet: Key, grant_id: UUID, data: Reason) -> None:
    service.revoke(db, user.id, outlet, grant_id, data.reason)


@router.get("/policies/{key}")
def history(db: DB, user: User, outlet: Key, key: Key) -> list[Revision]:
    return service.history(db, user.id, outlet, key)


@router.post("/policies/{key}", status_code=201)
def draft(db: DB, user: User, outlet: Key, key: Key, data: Draft) -> Revision:
    return service.draft(db, user.id, outlet, key, data)


@router.post("/policies/{key}/{revision}/delegate")
def delegate(
    db: DB, user: User, outlet: Key, key: Key, revision: UUID, data: Delegation
) -> Revision:
    return service.delegate(db, user.id, outlet, key, revision, data)


@router.post("/policies/{key}/{revision}/approve")
def approve(
    db: DB, user: User, outlet: Key, key: Key, revision: UUID, data: Reason
) -> Revision:
    return service.approve(db, user.id, outlet, key, revision, data.reason)


@router.get("/audit")
def audit(db: DB, user: User, outlet: Key) -> list[Event]:
    return service.events(db, user.id, outlet)


@router.get("/roles")
def matrix(db: DB, user: User, outlet: Key) -> RolePanel:
    return roles.panel(db, user.id, outlet)


@router.post("/roles/{role}/propose", status_code=204)
def propose(db: DB, user: User, outlet: Key, role: Key, data: RoleChange) -> None:
    roles.propose(db, user.id, outlet, role, data)


@router.post("/roles/{role}/approve", status_code=204)
def confirm(db: DB, user: User, outlet: Key, role: Key, data: RoleDecision) -> None:
    roles.confirm(db, user.id, outlet, role, data)


@router.post("/switch-role", status_code=204)
def switch(db: DB, user: User, outlet: Key, data: Switch) -> None:
    roles.switch(db, user.id, outlet, data)


@router.post("/staff/{grant_id}/boundaries", status_code=204)
def change_scope(
    db: DB, user: User, outlet: Key, grant_id: UUID, data: ScopeChange | Elevation
) -> None:
    boundaries.change(db, user.id, outlet, grant_id, data)


@router.get("/refund-policy")
def refund_policy(db: DB, user: User, outlet: Key) -> refunds.Panel:
    return refunds.panel(db, user.id, outlet)


@router.post("/refund-policy")
def revise_refunds(
    db: DB, user: User, outlet: Key, data: refunds.Proposal | refunds.Approval
) -> refunds.Revision:
    return refunds.change(db, user.id, outlet, data)


@router.get("/loyalty-policy")
def loyalty_policy(db: DB, user: User, outlet: Key) -> loyalty.Panel:
    return loyalty.panel(db, user.id, outlet)


@router.post("/loyalty-policy")
def revise_loyalty(
    db: DB,
    user: User,
    outlet: Key,
    data: loyalty.Proposal | loyalty.Approval | loyalty.Resolve,
) -> loyalty.Panel:
    return loyalty.change(db, user.id, outlet, data)


@router.get("/provenance-policy")
def provenance_policy(db: DB, user: User, outlet: Key) -> provenance.Panel:
    return provenance.panel(db, user.id, outlet)


@router.post("/provenance-policy")
def revise_provenance(
    db: DB, user: User, outlet: Key, data: provenance.Proposal | provenance.Approval
) -> provenance.Revision:
    return provenance.change(db, user.id, outlet, data)


@router.get("/settlement-policy")
def settlement_policy(db: DB, user: User, outlet: Key) -> settlement.Panel:
    return settlement.panel(db, user.id, outlet)


@router.post("/settlement-policy")
def revise_settlement(
    db: DB, user: User, outlet: Key, data: settlement.Proposal | settlement.Approval
) -> settlement.Revision:
    return settlement.change(db, user.id, outlet, data)


@router.get("/payout-policy")
def payout_policy(db: DB, user: User, outlet: Key) -> payout.Panel:
    return payout.panel(db, user.id, outlet)


@router.post("/payout-policy")
def revise_payout(
    db: DB, user: User, outlet: Key, data: payout.Proposal | payout.Approval
) -> payout.Revision:
    return payout.change(db, user.id, outlet, data)


@router.get("/tax-policy")
def tax_policy(db: DB, user: User, outlet: Key) -> tax.Panel:
    return tax.panel(db, user.id, outlet)


@router.post("/tax-policy")
def revise_tax(
    db: DB, user: User, outlet: Key, data: tax.Proposal | tax.Approval
) -> tax.Revision:
    return tax.change(db, user.id, outlet, data)


@router.get("/royalty-policy")
def royalty_policy(db: DB, user: User, outlet: Key) -> royalty.Panel:
    return royalty.panel(db, user.id, outlet)


@router.post("/royalty-policy")
def revise_royalty(
    db: DB, user: User, outlet: Key, data: royalty.Proposal | royalty.Approval
) -> royalty.Revision:
    return royalty.change(db, user.id, outlet, data)


@router.get("/bonus-policy")
def bonus_policy(db: DB, user: User, outlet: Key) -> bonus.Panel:
    return bonus.panel(db, user.id, outlet)


@router.post("/bonus-policy")
def revise_bonus(
    db: DB, user: User, outlet: Key, data: bonus.Proposal | bonus.Approval
) -> bonus.Revision:
    return bonus.change(db, user.id, outlet, data)


@router.get("/collection-policy")
def collection_policy(db: DB, user: User, outlet: Key) -> collection.Panel:
    return collection.panel(db, user.id, outlet)


@router.post("/collection-policy")
def revise_collection(
    db: DB, user: User, outlet: Key, data: collection.Proposal | collection.Approval
) -> collection.Revision:
    return collection.change(db, user.id, outlet, data)


@router.get("/referral-policy")
def referral_policy(db: DB, user: User, outlet: Key) -> referral.Panel:
    return referral.panel(db, user.id, outlet)


@router.post("/referral-policy")
def revise_referral(
    db: DB, user: User, outlet: Key, data: referral.Proposal | referral.Approval
) -> referral.Revision:
    return referral.change(db, user.id, outlet, data)


@router.post("/referral-review")
def review_referral(db: DB, user: User, outlet: Key, data: referral.Decision) -> bool:
    from app.features.partners.referrals import decide

    return decide(db, user.id, outlet, data)


@router.get("/wholesale-policy")
def wholesale_policy(db: DB, user: User, outlet: Key) -> wholesale.Panel:
    return wholesale.panel(db, user.id, outlet)


@router.post("/wholesale-policy")
def revise_wholesale(
    db: DB, user: User, outlet: Key, data: wholesale.Proposal | wholesale.Approval
) -> wholesale.Revision:
    return wholesale.change(db, user.id, outlet, data)
