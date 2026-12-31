"""Build a server-owned payout allocation and revalidate it at each decision."""

from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.delivery.models import Shipment
from app.features.governance import payout, settlement
from app.features.governance.models import Policy
from app.features.inventory.commands import check
from app.features.inventory.commands import now as clock
from app.features.orders.models import Order

from . import periods
from . import repository as repo
from .models import PayoutEvent as Event
from .models import Proposal
from .payout_view import Balance, Earning


def now() -> datetime:
    return clock()


def events(db: Session, outlet: str, owner: UUID) -> list[Event]:
    return list(
        db.scalars(
            select(Event)
            .filter_by(outlet=outlet, owner=owner)
            .order_by(Event.created, Event.id)
        )
    )


def payee(log: list[Event]) -> Event | None:
    last = next(
        (e for e in reversed(log) if e.action in ("verify_payee", "revoke_payee")), None
    )
    return last if last and last.action == "verify_payee" else None


def balance(
    db: Session,
    outlet: str,
    owner: UUID,
    config: payout.Revision,
    exclude: UUID | None = None,
) -> Balance:
    at = now()
    rules = config.proposal.rules
    log = events(db, outlet, owner)
    verified = bool(payee(log))
    rows = repo.proposals(db, outlet, owner)
    entries = [
        e for e in repo.entries(db, outlet, owner) if periods.eligible(e, "agent")
    ]
    covered = periods.covered(rows, "agent") if settlement.active(db, outlet) else None
    disputed = {
        r.parent
        for r in rows
        if r.kind == "dispute" and r.state in ("pending", "approved")
    }
    frozen = {
        key
        for r in rows
        if r.id in disputed and r.kind == "statement"
        for key in r.snapshot["entries"]
    }
    week = periods.local(at).isocalendar()[:2]
    paid = reserved = debits = credits = Decimal(0)
    used: dict[str, Decimal] = {}
    for r in rows:
        if r.kind != "withdraw":
            continue
        if r.state in ("approved", "pending") and r.id != exclude:
            reserved += r.amount
        if r.posted and r.state == "posted":
            if periods.local(r.posted).isocalendar()[:2] == week:
                paid += r.amount
            for key, amount in r.snapshot.get("allocation", {}).items():
                used[key] = used.get(key, Decimal()) + Decimal(amount)
    original = {e.source: e for e in entries if e.kind == "commission"}
    refunds = {e.reversal_of for e in entries if e.reversal_of}
    manual = {e.source: e for e in entries if e.kind == "bonus"}
    reviews = {e.target for e in log if e.action == "review_reversal"}
    last_review = {e.target: e.created for e in log if e.action == "review_hold"}
    holds = {e.target: e for e in log if e.action in ("hold", "release_hold")}
    for e in entries:
        if e.kind in ("agent_fee", "withdraw", "monthly_bonus_reversal"):
            debits -= e.amount
        if (
            e.kind in ("agent_credit", "monthly_bonus")
            and (covered is None or str(e.id) in covered)
            and str(e.id) not in frozen
        ):
            credits += e.amount
    result = []
    for source, e in original.items():
        bonus = manual.get(source)
        amount = e.amount + (bonus.amount if bonus else Decimal())
        recognized = e.amount if covered is None or str(e.id) in covered else Decimal()
        if bonus and (covered is None or str(bonus.id) in covered):
            recognized += bonus.amount
        spent = used.get(str(e.id), Decimal())
        days = rules.days
        if e.payout_policy:
            days = payout.render(
                db.get_one(Policy, e.payout_policy)
            ).proposal.rules.days
        clears = e.created + timedelta(days=days)
        hold = holds.get(e.id)
        held = bool(hold and hold.action != "release_hold")
        shipment = db.get(Shipment, source)
        order = db.get(Order, source)
        reversal = e.id in refunds
        if reversal:
            status = "reversed"
        elif not shipment or not order or order.state != "paid":
            status = "unverified sale"
        elif shipment.stage != "delivered":
            status = "return hold"
        elif held:
            status = "manual hold"
        elif str(e.id) in frozen or (bonus and str(bonus.id) in frozen):
            status = "disputed"
        elif not verified:
            status = "unverified payee"
        elif at < clears:
            status = "clearing"
        elif not recognized:
            status = "statement pending"
        elif recognized <= spent:
            status = "paid"
        else:
            status = "cleared"
        remaining = (
            max(Decimal(), recognized - spent) if status == "cleared" else Decimal()
        )
        # A paid sale subsequently reversed leaves the original debit outstanding.
        if not reversal:
            debits -= spent
        result.append(
            Earning(
                entry=e.id,
                source=source,
                amount=amount,
                remaining=remaining,
                clears=clears,
                status=status,
                held=held,
                review_due=max(
                    hold.created if hold else e.created,
                    last_review.get(e.id, e.created),
                )
                + timedelta(days=rules.review_days)
                if status
                in (
                    "manual hold",
                    "unverified sale",
                    "unverified payee",
                    "return hold",
                    "disputed",
                )
                else None,
                reversal_review=reversal and spent > 0 and e.id not in reviews,
            )
        )
    from . import bonuses

    debits += bonuses.reserve(db, outlet, owner, frozen)
    pending = any(line.reversal_review for line in result)
    available = (
        sum((line.remaining for line in result), Decimal())
        + credits
        - debits
        - reserved
    )
    requestable = (
        max(Decimal(), min(available, rules.maximum - paid - reserved))
        if rules.enabled and verified and not pending and not reserved
        else Decimal()
    )
    return Balance(
        owner=owner,
        version=config.version,
        rules=rules,
        verified=verified,
        weekly_paid=paid,
        reserved=reserved,
        available=available,
        requestable=requestable,
        earnings=result,
        credits=credits,
        adjustment_pending=pending,
    )


def plan(
    db: Session,
    outlet: str,
    owner: UUID,
    amount: Decimal,
    config: payout.Revision,
    exclude: UUID | None = None,
) -> dict[str, Any]:
    a = repo.active(db, outlet, owner, "agent")
    b = balance(db, outlet, owner, config, exclude)
    check(b.rules.minimum <= amount <= b.requestable)
    bank = payee(events(db, outlet, owner))
    assert bank
    remaining = amount
    allocation: dict[str, str] = {}
    for e in b.earnings:
        take = min(e.remaining, remaining)
        if take:
            allocation[str(e.entry)] = format(take, ".2f")
            remaining -= take
    check(remaining <= b.credits)
    return {
        "payout_version": config.version,
        "agreement": a.version,
        "verification": str(bank.id),
        "allocation": allocation,
        "credits": format(remaining, ".2f"),
    }


def validate(db: Session, r: Proposal, config: payout.Revision) -> None:
    check(r.snapshot.get("payout_version") == config.version)
    snapshot = plan(db, r.outlet, r.owner, r.amount, config, r.id)
    check(all(r.snapshot.get(k) == v for k, v in snapshot.items()))


def checked(db: Session, r: Proposal) -> Event:
    row = db.scalar(
        select(Event).filter_by(
            outlet=r.outlet, owner=r.owner, target=r.id, action="finance_check"
        )
    )
    if not row:
        raise HTTPException(409)
    return row
