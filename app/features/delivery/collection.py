"""Order-bound passes, desk custody and pickup inbox reminders."""

from datetime import timedelta
from hmac import compare_digest
from secrets import token_hex
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import collection
from app.features.governance.audit import record
from app.features.governance.models import Policy
from app.features.identity.service import digest
from app.features.inventory.commands import check, lock, now
from app.features.inventory.service import fulfillment_stock
from app.features.orders import service as orders
from app.features.orders.models import Order

from . import repository as repo
from .models import Shipment, Step
from .schemas import Fulfill, IssuedPass, PickupPass, PickupView

DESK = {"collect", "accept_pickup", "return_pickup"}
ISSUES = {"pickup_damage", "pickup_missing"}
CUSTOM = {"send_pickup", "accept_pickup", "return_pickup", "resolve_pickup", *ISSUES}


def terms(db: Session, s: Shipment) -> collection.Revision:
    if not s.pickup_policy:
        raise HTTPException(409)
    return collection.render(db.get_one(Policy, s.pickup_policy))


def view(db: Session, s: Shipment) -> PickupView | None:
    if not s.pickup_policy:
        return None
    p = terms(db, s)
    return PickupView(
        revision=p.version,
        hours=p.proposal.rules.hours,
        delegates=p.proposal.rules.delegates,
        deadline=s.pickup_deadline,
        expired=bool(s.pickup_deadline and now() >= s.pickup_deadline),
        issued=bool(s.pickup_digest and s.stage == "ready"),
        delegated=bool(s.pickup_delegate),
        custodian=s.pickup_custodian or s.outlet,
    )


def issue(db: Session, actor: UUID, id: UUID, d: PickupPass) -> IssuedPass:
    lock(db, "delivery-step:" + str(actor) + ":" + str(d.key))
    row = db.scalar(select(Order).filter_by(id=id, owner=actor).with_for_update())
    if not row:
        raise HTTPException(404)
    s = repo.shipment(db, id)
    rules = terms(db, s).proposal.rules
    check(
        d.version == s.version and s.stage == "ready" and row.state in ("paid", "cod")
    )
    check(not d.delegate or rules.delegates, 403)
    check(not db.scalar(select(Step.id).filter_by(actor=actor, key=d.key)))
    if not s.pickup_deadline or now() >= s.pickup_deadline:
        raise HTTPException(409)
    code = token_hex(8)
    s.pickup_digest = digest(code)
    s.pickup_delegate = d.delegate
    s.version += 1
    db.add(
        Step(
            order_id=id,
            actor=actor,
            key=d.key,
            outlet=None,
            action="pickup_pass",
            version=s.version,
            stage=s.stage,
            data={"reason": d.reason, "delegated": bool(d.delegate)},
            at=now(),
        )
    )
    record(db, actor, "collection.pass", id, s.outlet, d.reason)
    return IssuedPass(code=code, version=s.version, deadline=s.pickup_deadline)


def payload(d: Fulfill) -> dict[str, Any]:
    data = d.model_dump(mode="json")
    if d.pickup_code:
        data["pickup_code"] = digest(d.pickup_code)
    if d.delegate:
        data["delegate"] = digest(d.delegate)
    return data


def ready(db: Session, s: Shipment) -> None:
    r = terms(db, s).proposal.rules
    at = now()
    s.stage = "ready"
    s.pickup_deadline = at + timedelta(hours=r.hours)
    s.pickup_reminder = at + timedelta(hours=r.reminder) if r.reminder else None


def route(db: Session, actor: UUID, s: Shipment, d: Fulfill, outlet: str) -> bool:
    action = d.action
    if not s.pickup_policy:
        check(action not in CUSTOM and not d.pickup_code and not d.delegate)
        return False
    stage = s.stage
    cross = s.desk != s.outlet
    expired = bool(s.pickup_deadline and now() >= s.pickup_deadline)
    if action == "send_pickup":
        check(cross and stage == "packed")
        s.stage = "pickup_transit"
    elif action == "accept_pickup":
        check(cross and stage == "pickup_transit")
        s.pickup_custodian = outlet
        ready(db, s)
    elif action == "return_pickup":
        check(cross and stage == "ready" and expired)
        s.stage = "pickup_return"
    elif action in ISSUES:
        check(
            outlet == s.pickup_custodian
            and stage in ("ready", "pickup_transit", "pickup_return")
        )
        s.stage = "pickup_issue"
    elif action == "resolve_pickup":
        check(stage == "pickup_issue")
        issue = repo.history(db, s.order_id)[-1]
        check(issue.action in ISSUES and actor != issue.actor, 403)
        fulfillment_stock(db, actor, s.outlet, s.order_id, "uncollected")
        s.pickup_custodian = s.outlet
        s.stage = "held"
    else:
        if action == "collect":
            check(stage == "ready" and not expired and s.pickup_custodian == outlet)
            check(
                s.pickup_digest
                and d.pickup_code
                and compare_digest(s.pickup_digest, digest(d.pickup_code)),
                403,
            )
            assert d.pickup_code
            check(s.pickup_delegate == d.delegate, 403)
            check(
                d.proof
                and d.pickup_code not in d.proof
                and d.pickup_code not in d.reason,
                422,
            )
            s.pickup_custodian = "recipient"
        if action == "unpick":
            check(stage != "ready")
        if action == "uncollected":
            check(expired and stage == ("pickup_return" if cross else "ready"))
            s.pickup_custodian = s.outlet
            s.stage = "ready"
        return False
    return True


def remind(db: Session, outlet: str | None = None) -> bool:
    at = now()
    q = select(Shipment).where(
        Shipment.stage == "ready",
        Shipment.pickup_reminder <= at,
        Shipment.pickup_deadline > at,
    )
    if outlet:
        q = q.filter_by(outlet=outlet)
    row = db.scalar(
        q.order_by(Shipment.pickup_reminder).limit(1).with_for_update(skip_locked=True)
    )
    if not row:
        return False
    row.pickup_reminder = None
    orders.delivery_notice(db, row.order_id, "pickup reminder", row.version)
    return True
