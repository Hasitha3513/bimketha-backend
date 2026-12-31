"""Independent monthly franchise receivables. No automatic settlement offsets."""

from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal
from typing import Any, Literal
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.schemas import Label
from app.features.governance import royalty, settlement
from app.features.governance.audit import record
from app.features.governance.models import Policy
from app.features.governance.schemas import Reason
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now

from . import periods, reconciliation
from . import repository as repo
from .models import Agreement
from .models import RoyaltyEvent as Event
from .rewards import money
from .royalty_view import Line, Receipt, Statement, Summary


class Draft(Reason):
    key: UUID
    owner: UUID
    action: Literal["statement", "payment", "offset"]
    reference: Label
    amount: Decimal = Field(max_digits=20, decimal_places=2)
    month: date | None = None


class Decide(Reason):
    key: UUID
    owner: UUID
    action: Literal["approve", "post", "reject"]
    target: UUID


class Activity(BaseModel):
    id: UUID
    actor: UUID
    target: UUID
    action: str
    reason: str
    reference: str | None
    amount: Decimal | None


class Account(BaseModel):
    owner: UUID
    name: str
    balance: Decimal
    overdue: Decimal
    offsets: bool
    preview: Statement | None
    pending: Activity | None
    reviewer: UUID | None
    history: list[Activity]
    statements: list[Statement]
    receipts: list[Receipt]


class Desk(BaseModel):
    actor: UUID
    role: str
    accounts: list[Account]


def fee(r: royalty.Rules, base: Decimal) -> Decimal:
    upper = max(Decimal(), base - r.threshold) if r.threshold else Decimal()
    return money(((base - upper) * r.rate + upper * (r.upper_rate or 0)) / 100)


def preview(db: Session, outlet: str, owner: UUID, used: set[UUID]) -> Statement | None:
    entries = [
        e
        for e in repo.entries(db, outlet, owner)
        if e.royalty_policy and e.kind in ("turnover", "turnover_reversal")
    ]
    pending = [e for e in entries if e.id not in used]
    if not pending:
        return None
    month = periods.local(pending[0].created).replace(day=1)
    following = periods.end(month, "monthly") + timedelta(days=1)
    if following > periods.today():
        return None
    by_id = {e.id: e for e in entries}
    running: dict[tuple[UUID, date], Decimal] = {}
    lines = []
    latest_version = 0
    day = 1
    revisions: dict[UUID, royalty.Revision] = {}
    for e in entries:
        if periods.local(e.created) >= following:
            break
        origin = e.origin or e.reversal_of
        sale = by_id[origin] if origin else e
        assert sale.royalty_policy
        key = (sale.royalty_policy, periods.local(sale.created).replace(day=1))
        before = running.get(key, Decimal())
        running[key] = before + e.amount
        if e.id in used:
            continue
        if sale.royalty_policy not in revisions:
            revisions[sale.royalty_policy] = royalty.render(
                db.get_one(Policy, sale.royalty_policy)
            )
        rev = revisions[sale.royalty_policy]
        rules = rev.proposal.rules
        if rev.version > latest_version:
            latest_version = rev.version
            day = min(rules.due_day, monthrange(following.year, following.month)[1])
        lines.append(
            Line(
                entry=e.id,
                source=e.source,
                original=origin,
                amount=e.amount,
                revision=rev.version,
                agreement_version=e.revision,
                rate=rules.rate,
                threshold=rules.threshold,
                upper_rate=rules.upper_rate,
                fee=fee(rules, running[key]) - fee(rules, before),
            )
        )
    return Statement(
        month=month,
        due=following.replace(day=day),
        turnover=sum((x.amount for x in lines), Decimal()),
        amount=sum((x.fee for x in lines), Decimal()),
        lines=lines,
    )


def activity(e: Event) -> Activity:
    return Activity(
        id=e.id,
        actor=e.actor,
        target=e.target,
        action=e.action,
        reason=e.command["reason"],
        reference=e.command.get("reference"),
        amount=e.command.get("amount"),
    )


def account(db: Session, a: Agreement, enabled: bool) -> Account:
    events = list(
        db.scalars(
            select(Event)
            .filter_by(outlet=a.outlet, owner=a.owner)
            .order_by(Event.created, Event.id)
        )
    )
    drafts = {e.id: e for e in events if e.action in ("statement", "payment", "offset")}
    done = {e.target for e in events if e.action in ("post", "reject")}
    pending = next((e for e in drafts.values() if e.id not in done), None)
    reviewer = next(
        (
            e.actor
            for e in events
            if pending and e.target == pending.id and e.action == "approve"
        ),
        None,
    )
    statements = []
    credits = Decimal()
    receipts = []
    for event in events:
        if event.action != "post":
            continue
        row = drafts[event.target]
        if row.action == "statement":
            statements.append(Statement.model_validate(row.details))
        else:
            credits += Decimal(row.command["amount"])
            receipts.append(
                Receipt(
                    id=event.id,
                    kind=row.action,
                    amount=Decimal(row.command["amount"]),
                    posted=periods.local(event.created),
                )
            )
    used = {x.entry for s in statements for x in s.lines}
    balance = sum((s.amount for s in statements), Decimal()) - credits
    overdue = (
        sum(
            (s.amount for s in statements if s.due < periods.today() or s.amount < 0),
            Decimal(),
        )
        - credits
    )
    return Account(
        owner=a.owner,
        name=a.terms["name"],
        receipts=receipts,
        balance=balance,
        overdue=max(Decimal(), overdue),
        preview=preview(db, a.outlet, a.owner, used),
        offsets=enabled,
        pending=activity(pending) if pending else None,
        reviewer=reviewer,
        statements=statements,
        history=[activity(e) for e in reversed(events)],
    )


def desk(db: Session, actor: UUID, outlet: str) -> Desk:
    role = reconciliation.permissions(db, actor, outlet)
    lock(db, "partners:" + outlet)
    revision = royalty.active(db, outlet)
    return Desk(
        actor=actor,
        role=role,
        accounts=[
            account(db, a, bool(revision and revision.proposal.rules.offsets))
            for a in db.scalars(
                select(Agreement).filter_by(outlet=outlet, kind="franchise")
            )
        ],
    )


def verify(view: Account, d: Draft) -> dict[str, Any]:
    if d.action == "statement":
        s = view.preview
        if not s or (s.month, s.amount) != (d.month, d.amount):
            raise HTTPException(409)
        return s.model_dump(mode="json")
    check(d.month is None and 0 < d.amount <= view.balance)
    check(d.action != "offset" or view.offsets)
    return {}


def execute(db: Session, actor: UUID, outlet: str, d: Draft | Decide) -> Desk:
    lock(db, "royalty:" + str(actor) + str(d.key))
    lock(db, "outlet:" + outlet)
    view = desk(db, actor, outlet)
    check(actor != d.owner, 403)
    payload = d.model_dump(mode="json")
    prior = db.scalar(select(Event).filter_by(actor=actor, key=d.key))
    if prior:
        check(prior.outlet == outlet and prior.command == payload)
        return view
    a = next((x for x in view.accounts if x.owner == d.owner), None)
    config = royalty.active(db, outlet)
    if not a or not config:
        raise HTTPException(409)
    details = {}
    slot = None
    if isinstance(d, Draft):
        check(view.role in ("finance", "both"), 403)
        check(not a.pending)
        details = verify(a, d)
        target = d.owner
        slot = d.reference.casefold()
        check(not db.scalar(select(Event.id).filter_by(outlet=outlet, slot=slot)))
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
            check(row.details == verify(a, Draft.model_validate(row.command)))
            if row.action == "offset":
                check(row.policy == config.id)
    event = Event(
        actor=actor,
        key=d.key,
        owner=d.owner,
        outlet=outlet,
        action=d.action,
        slot=slot,
        policy=config.id,
        target=target,
        command=payload,
        details=details,
        created=now(),
    )
    db.add(event)
    db.flush()
    record(db, actor, "d02." + d.action, event.id, outlet, d.reason)
    return desk(db, actor, outlet)


def summary(db: Session, contracts: list[Agreement]) -> Summary | None:
    for a in contracts:
        if a.kind == "franchise":
            result = account(db, a, False)
            if result.statements:
                return Summary(
                    balance=result.balance,
                    receipts=result.receipts,
                    overdue=result.overdue,
                    statements=result.statements,
                )
    return None
