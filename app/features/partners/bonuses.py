"""D01. Monthly eligibility, independent review and linked ledger adjustments."""

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.delivery.models import Shipment
from app.features.governance import bonus, settlement
from app.features.governance.audit import record
from app.features.governance.models import Policy
from app.features.governance.schemas import Reason
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now
from app.features.orders.models import Order
from app.features.pos.models import Review

from . import payouts, periods, reconciliation, rewards
from . import repository as repo
from .bonus_view import Month, SaleLine
from .models import Agreement, Entry
from .models import BonusEvent as Event


class Draft(Reason):
    action: Literal["review"]
    owner: UUID
    key: UUID
    month: date
    amount: Decimal = Field(max_digits=16, decimal_places=2)


class Decide(Reason):
    action: Literal["approve", "post", "reject"]
    owner: UUID
    key: UUID
    target: UUID


class Activity(BaseModel):
    id: UUID
    actor: UUID
    target: UUID
    action: str
    reason: str
    month: date
    amount: Decimal


class Account(BaseModel):
    owner: UUID
    name: str
    months: list[Month]
    pending: Activity | None
    reviewer: UUID | None
    history: list[Activity]


class Desk(BaseModel):
    actor: UUID
    role: str
    accounts: list[Account]


def accrue(
    db: Session, outlet: str, a: Agreement, source: UUID, total: Decimal, *, web: bool
) -> None:
    config = bonus.active(db, outlet)
    if not config or total <= 0:
        return
    rules = config.proposal.rules
    if rules.enabled and (rules.web if web else rules.pos):
        rewards.append(
            db,
            outlet,
            a.owner,
            source,
            "bonus_basis",
            total,
            a.version,
            bonus_id=config.id,
        )


def pos_sale(
    db: Session, outlet: str, code: UUID, source: UUID, total: Decimal
) -> None:
    lock(db, "partners:" + outlet)
    a = db.get(Agreement, code)
    if a and a.kind == "agent" and a.outlet == outlet and repo.enabled(db, a):
        accrue(db, outlet, a, source, total, web=False)


def months(db: Session, outlet: str, owner: UUID) -> list[Month]:
    rows = repo.entries(db, outlet, owner)
    grouped: dict[date, list[Entry]] = {}
    returns: dict[UUID, Decimal] = {}
    commissions = {e.source: e.id for e in rows if e.kind == "commission"}
    awards: dict[UUID, Entry] = {}
    for e in rows:
        if e.kind == "bonus_basis":
            grouped.setdefault(periods.local(e.created).replace(day=1), []).append(e)
        if e.kind == "monthly_bonus":
            assert e.origin
            awards[e.origin] = e
        link = e.reversal_of or e.origin
        if link and e.kind in ("bonus_basis_reversal", "monthly_bonus_reversal"):
            returns[link] = returns.get(link, Decimal()) + e.amount
    if not grouped:
        return []
    open_returns = set(
        db.scalars(
            select(Review.receipt).where(
                Review.outlet == outlet,
                Review.kind.in_(["exchange", "partial", "reverse"]),
                Review.state.in_(["pending", "approved"]),
            )
        )
    )
    requests = repo.proposals(db, outlet, owner)
    disputes = {
        r.parent
        for r in requests
        if r.kind == "dispute" and r.state in ("pending", "approved")
    }
    frozen = {
        k
        for s in requests
        if s.id in disputes and s.kind == "statement"
        for k in s.snapshot["entries"]
    }
    holds = {
        x.target: x.action == "hold"
        for x in payouts.events(db, outlet, owner)
        if x.action in ("hold", "release_hold")
    }
    result = []
    at = now()
    today = periods.local(at)
    for month, entries in grouped.items():
        first = entries[0]
        assert first.bonus_policy
        rev = bonus.render(db.get_one(Policy, first.bonus_policy))
        rules = rev.proposal.rules
        following = periods.end(month, "monthly") + timedelta(days=1)
        due = following.replace(
            day=min(rules.due_day, monthrange(following.year, following.month)[1])
        )
        lines = []
        sales = cleared = Decimal()
        held = 0
        clears = first.created
        for sale in entries:
            amount = sale.amount + returns.get(sale.id, Decimal())
            sales += amount
            release = sale.created + timedelta(days=rules.days)
            if amount > 0:
                clears = max(clears, release)
            entry = commissions.get(sale.source)
            shipment = db.get(Shipment, sale.source)
            if amount <= 0:
                status = "Returned"
            elif entry and (str(entry) in frozen or holds.get(entry)):
                status = "Dispute or manual hold"
                held += 1
            elif sale.source in open_returns or (
                shipment
                and (
                    shipment.stage != "delivered"
                    or db.get_one(Order, sale.source).state != "paid"
                )
            ):
                status = "Return review"
                held += 1
            elif release > at:
                status = "Clearing"
            else:
                status = "Cleared"
                cleared += amount
            lines.append(
                SaleLine(
                    entry=sale.id,
                    channel="Web" if shipment else "POS",
                    date_local=periods.local(sale.created),
                    original=sale.amount,
                    returned=sale.amount - amount,
                    net=amount,
                    status=status,
                )
            )
        award = min(rules.fixed, rules.cap)
        original = awards.get(first.id)
        if original and str(original.id) in frozen:
            held += 1
        posted = (
            original.amount + returns.get(original.id, Decimal())
            if original
            else Decimal()
        )
        delta = Decimal()
        if following <= today and not held and clears <= at:
            delta = (award if cleared >= rules.threshold else Decimal()) - posted
        result.append(
            Month(
                lines=lines,
                month=month,
                revision=rev.version,
                threshold=rules.threshold,
                award=award,
                due=due,
                sales=sales,
                cleared=cleared,
                held=held,
                clears=clears,
                closed=following <= today,
                posted=posted,
                adjustment=delta,
                overdue=delta > 0 and today > due,
                entry=original.id if original else None,
            )
        )
    return result


def reserve(
    db: Session, outlet: str, owner: UUID, frozen: set[str] | None = None
) -> Decimal:
    if not db.scalar(
        select(Entry.id)
        .filter_by(outlet=outlet, owner=owner, kind="monthly_bonus")
        .limit(1)
    ):
        return Decimal()
    covered = (
        periods.covered(repo.proposals(db, outlet, owner), "agent")
        if settlement.active(db, outlet)
        else None
    )
    return sum(
        (
            m.posted
            for m in months(db, outlet, owner)
            if m.posted
            and (m.held or m.adjustment < 0)
            and (covered is None or str(m.entry) in covered)
            and str(m.entry) not in (frozen or set())
        ),
        Decimal(),
    )


def activity(e: Event) -> Activity:
    return Activity(
        id=e.id,
        actor=e.actor,
        target=e.target,
        action=e.action,
        reason=e.command["reason"],
        month=e.details["month"],
        amount=e.details["amount"],
    )


def account(db: Session, a: Agreement) -> Account:
    events = list(
        db.scalars(
            select(Event)
            .filter_by(outlet=a.outlet, owner=a.owner)
            .order_by(Event.created.desc(), Event.id)
        )
    )
    done = {e.target for e in events if e.action in ("post", "reject")}
    pending = next(
        (e for e in events if e.action == "review" and e.id not in done), None
    )
    reviewer = next(
        (
            e.actor
            for e in events
            if pending and e.target == pending.id and e.action == "approve"
        ),
        None,
    )
    return Account(
        owner=a.owner,
        name=a.terms["name"],
        months=months(db, a.outlet, a.owner),
        pending=activity(pending) if pending else None,
        reviewer=reviewer,
        history=[activity(e) for e in events],
    )


def desk(db: Session, actor: UUID, outlet: str) -> Desk:
    role = reconciliation.permissions(db, actor, outlet)
    lock(db, "partners:" + outlet)
    return Desk(
        actor=actor,
        role=role,
        accounts=[
            account(db, a)
            for a in db.scalars(
                select(Agreement).filter_by(outlet=outlet, kind="agent")
            )
        ],
    )


def verify(db: Session, outlet: str, a: Account, d: Draft) -> dict[str, Any]:
    m = next((x for x in a.months if x.month == d.month), None)
    if not m or not m.adjustment or m.adjustment != d.amount:
        raise HTTPException(409)
    entries = [
        e
        for e in repo.entries(db, outlet, a.owner)
        if e.kind == "bonus_basis"
        and periods.local(e.created).replace(day=1) == d.month
    ]
    first = entries[0]
    return {
        "month": d.month.isoformat(),
        "amount": str(m.adjustment),
        "sales": str(m.sales),
        "policy": str(first.bonus_policy),
        "revision": m.revision,
        "origin": str(m.entry or first.id),
        "sources": [line.model_dump(mode="json") for line in m.lines],
    }


def execute(db: Session, actor: UUID, outlet: str, d: Draft | Decide) -> Desk:
    lock(db, "bonus:" + str(actor) + str(d.key))
    lock(db, "outlet:" + outlet)
    view = desk(db, actor, outlet)
    check(actor != d.owner, 403)
    payload = d.model_dump(mode="json")
    prior = db.scalar(select(Event).filter_by(actor=actor, key=d.key))
    if prior:
        check(prior.outlet == outlet and prior.command == payload)
        return view
    a = next((x for x in view.accounts if x.owner == d.owner), None)
    config = bonus.active(db, outlet)
    if not a or not config:
        raise HTTPException(409)
    details = {}
    if isinstance(d, Draft):
        check(view.role in ("finance", "both"), 403)
        check(not a.pending)
        details = verify(db, outlet, a, d)
        target = d.owner
    else:
        target = d.target
        if not a.pending or a.pending.id != target:
            raise HTTPException(409)
        row = db.get_one(Event, target)
        if d.action == "post":
            check(
                view.role in ("finance", "both") and a.reviewer and a.reviewer != actor,
                403,
            )
            assert a.reviewer
            active_account(db, a.reviewer)
            check(reconciliation.permissions(db, a.reviewer, outlet) == "owner", 403)
        else:
            check(view.role == "owner" and actor != row.actor, 403)
            if d.action == "approve":
                check(not a.reviewer)
        if d.action != "reject":
            gate = settlement.active(db, outlet)
            if gate:
                reconciliation.ready(db, outlet, gate)
            active_account(db, row.actor)
            check(
                reconciliation.permissions(db, row.actor, outlet)
                in ("finance", "both"),
                403,
            )
            check(
                row.details == verify(db, outlet, a, Draft.model_validate(row.command))
            )
        details = row.details
        if d.action == "post":
            amount = Decimal(details["amount"])
            rewards.append(
                db,
                outlet,
                d.owner,
                row.id,
                "monthly_bonus" if amount > 0 else "monthly_bonus_reversal",
                amount,
                details["revision"],
                origin=UUID(details["origin"]),
                bonus_id=row.policy,
            )
    slot = None
    if d.action == "post":
        kind = "award" if Decimal(details["amount"]) > 0 else "adjustment"
        slot = f"{d.owner}:{details['month']}:{kind}"
    event = Event(
        slot=slot,
        actor=actor,
        key=d.key,
        owner=d.owner,
        outlet=outlet,
        action=d.action,
        policy=UUID(details["policy"]),
        target=target,
        command=payload,
        details=details,
        created=now(),
    )
    db.add(event)
    db.flush()
    record(db, actor, "d01." + d.action, event.id, outlet, d.reason)
    return desk(db, actor, outlet)
