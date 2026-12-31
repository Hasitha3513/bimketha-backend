"""Sandbox member statements. Never accept balances or account ids from shoppers."""

from collections import defaultdict
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, lock, now
from app.features.partners import loyalty, repository, rewards

from .member_schemas import (
    Apply,
    Birthday,
    InstrumentView,
    Issue,
    MemberCase,
    MemberCommand,
    MemberDecision,
    MemberReceipt,
    MemberView,
    Movement,
    Spend,
)
from .models import MemberEvent as Event


def events(db: Session, outlet: str, owner: UUID | None) -> list[Event]:
    stmt = select(Event).where(Event.outlet == outlet)
    if owner:
        stmt = stmt.where(Event.owner == owner)
    return list(db.scalars(stmt.order_by(Event.created, Event.id)))


def instrument(row: Event, rows: list[Event], at: datetime) -> InstrumentView:
    data = Issue.model_validate(row.payload)
    entries = [
        Movement(
            id=row.id,
            action="issue",
            amount=data.amount,
            created=row.created,
            target=None,
        )
    ]
    spent = {
        e.id: Decimal(e.payload["amount"])
        for e in rows
        if e.target == row.id and e.action == "spend"
    }
    for e in rows:
        if e.id in spent:
            amount = -spent[e.id]
        elif e.target in spent and e.action == "refund":
            assert e.target
            amount = spent[e.target]
        else:
            continue
        entries.append(
            Movement(
                id=e.id,
                action=e.action,
                amount=amount,
                created=e.created,
                target=e.target,
            )
        )
    net = sum((entry.amount for entry in entries), Decimal(0))
    return InstrumentView(
        id=row.id,
        kind=data.kind,
        expires=data.expires,
        version=len(entries) - 1,
        entries=entries,
        balance=net if data.expires > at else Decimal(0),
        expired=net if data.expires <= at else Decimal(0),
    )


def statement(db: Session, outlet: str, actor: UUID, staff: bool) -> MemberView:
    lock(db, "members:" + outlet)
    if staff:
        require(db, actor, outlet, *REVIEWERS, area="customers")
    rows = events(db, outlet, None if staff else actor)
    children: dict[UUID, list[Event]] = defaultdict(list)
    for event in rows:
        if event.target:
            children[event.target].append(event)
    cases = []
    instruments = []
    totals = {k: Decimal(0) for k in ("wallet", "voucher", "gift_card")}
    at = now()
    for row in rows:
        if row.action not in ("issue", "apply"):
            continue
        decisions = {e.action: e.actor for e in children[row.id]}
        state = (
            "rejected"
            if "reject" in decisions
            else "posted"
            if "post" in decisions
            else "approved"
            if "approve" in decisions
            else "pending"
        )
        d = row.payload
        if row.action == "issue":
            description = (
                f"{d['kind']} · LKR {d['amount']} · {d['expires']} · {d['reason']}"
            )
            if state == "posted":
                charges = children[row.id]
                refunds = [
                    refund for charge in charges for refund in children[charge.id]
                ]
                activity = sorted(charges + refunds, key=lambda e: (e.created, e.id))
                item = instrument(row, activity, at)
                instruments.append(item)
                if row.owner == actor:
                    totals[item.kind] += item.balance
        else:
            description = f"{d['role']} · {d['note']}"
        cases.append(
            MemberCase(
                id=row.id,
                owner=row.owner,
                action=row.action,
                state=state,
                description=description,
                mine=actor in (row.actor, row.owner),
                reviewer=decisions.get("approve") == actor,
            )
        )
    lock(db, "partners:" + outlet)
    entries = repository.entries(db, outlet, actor)

    def net(kind: str) -> Decimal:
        return sum(
            (e.amount for e in entries if e.kind.removesuffix("_reversal") == kind),
            Decimal(0),
        )

    earned = net("loyalty")
    programme = loyalty.statement(db, outlet, actor)
    day = next(
        (
            r.payload["month_day"]
            for r in reversed(rows)
            if r.owner == actor and r.action == "birthday"
        ),
        None,
    )
    return MemberView(
        programme=programme,
        birthday_month_day=day,
        birthday_offer=programme.active.rules.birthday
        if programme.active and day == at.astimezone(loyalty.ZONE).strftime("%m-%d")
        else None,
        cases=cases,
        instruments=instruments,
        totals=totals,
        points=rewards.balance(db, outlet, actor, "redeem"),
        loyalty=earned,
        referral=net("referral"),
        tier=programme.tier,
    )


def execute(
    db: Session, outlet: str, actor: UUID, data: MemberCommand
) -> MemberReceipt:
    lock(db, f"member-key:{actor}/{data.key}")
    lock(db, "members:" + outlet)
    if isinstance(data, Issue):
        require(db, actor, outlet, "manager", area="customers")
    elif isinstance(data, MemberDecision):
        require(db, actor, outlet, *REVIEWERS, area="customers")
    payload = data.model_dump(mode="json")
    old = db.scalar(select(Event).filter_by(actor=actor, key=data.key))
    if old:
        check(old.outlet == outlet and old.payload == payload)
        return MemberReceipt.model_validate(old)
    owner = actor
    target = None
    step = 0
    if isinstance(data, Issue):
        check(data.owner != actor, 403)
        active_account(db, data.owner)
        check(data.expires > now(), 422)
        owner = data.owner
    elif isinstance(data, Birthday):
        pass
    elif isinstance(data, Apply):
        own = events(db, outlet, owner)
        closed = {e.target for e in own if e.action in ("approve", "reject")}
        check(
            not any(
                e.action == "apply"
                and e.payload["role"] == data.role
                and e.id not in closed
                for e in own
            )
        )
    else:
        target = data.target
        row = db.get(Event, target)
        check(row and row.outlet == outlet, 404)
        assert row
        owner = row.owner
        rows = events(db, outlet, owner)
        decisions = {e.action: e.actor for e in rows if e.target == target}
        if isinstance(data, Spend):
            check(owner == actor and row.action == "issue", 404)
            check("post" in decisions)
            item = instrument(row, rows, now())
            check(data.version == item.version and data.amount <= item.balance)
            step = data.version
        else:
            check(actor not in (owner, row.actor), 403)
            if data.action == "refund":
                check(row.action == "spend" and "refund" not in decisions)
            else:
                check(row.action in ("apply", "issue"))
                if data.action == "post":
                    check(
                        row.action == "issue"
                        and "post" not in decisions
                        and decisions.get("approve") == actor
                    )
                    require(db, row.actor, outlet, "manager", area="customers")
                    active_account(db, owner)
                    check(Issue.model_validate(row.payload).expires > now())
                else:
                    check(not decisions)
    event = Event(
        actor=actor,
        owner=owner,
        outlet=outlet,
        key=data.key,
        action=data.action,
        payload=payload,
        target=target,
        step=step,
        created=now(),
    )
    db.add(event)
    db.flush()
    record(
        db,
        actor,
        "member." + data.action,
        event.id,
        outlet,
        getattr(data, "reason", ""),
    )
    return MemberReceipt.model_validate(event)
