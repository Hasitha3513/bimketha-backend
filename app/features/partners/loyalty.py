"""Project immutable rewards in posting order. Expiry never edits a sale."""

from calendar import monthrange
from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID
from zoneinfo import ZoneInfo

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import loyalty as policies
from app.features.governance.models import Audit
from app.features.inventory.commands import check, now

from . import repository as repo
from .models import Entry

ZONE = ZoneInfo("Asia/Colombo")


class Notice(BaseModel):
    points: Decimal
    expires: datetime
    revision: int


class Statement(BaseModel):
    active: policies.Public | None
    scheduled: list[policies.Public]
    notices: list[Notice]
    annual: Decimal
    expired: Decimal
    balance: Decimal
    review: UUID | None
    tier: str


@dataclass
class Lot:
    source: UUID
    amount: Decimal
    expires: datetime | None
    notice: int
    revision: int
    expired: Decimal = Decimal(0)


def expiry(at: datetime, months: int) -> datetime:
    local = at.astimezone(ZONE)
    years, m = divmod(local.month - 1 + months, 12)
    y = local.year + years
    return local.replace(
        year=y, month=m + 1, day=min(local.day, monthrange(y, m + 1)[1])
    )


def project(
    rows: list[Entry],
    versions: list[policies.Revision],
    reviewed: set[UUID],
    at: datetime,
) -> Statement:
    rules = {r.id: r.proposal.rules for r in versions}
    active = next(
        (v for v in versions if not v.proposal.starts or v.proposal.starts <= at), None
    )
    scheduled = [
        policies.public(v)
        for v in versions
        if v.proposal.starts
        and v.proposal.starts > at
        and (not active or v.version > active.version)
    ]
    lots: list[Lot] = []
    issued: dict[UUID, Lot] = {}
    spent: dict[UUID, list[tuple[Lot, Decimal]]] = {}
    created = {r.id: r.created for r in rows}
    annual = debt = Decimal(0)
    review = None

    def expire(t: datetime) -> None:
        for lot in lots:
            if lot.expires and lot.expires <= t:
                lot.expired += lot.amount
                lot.amount = Decimal(0)

    def consume(amount: Decimal, allocation: list[tuple[Lot, Decimal]]) -> Decimal:
        for lot in lots:
            take = min(amount, lot.amount)
            if take:
                allocation.append((lot, take))
                lot.amount -= take
                amount -= take
            if not amount:
                break
        return amount

    for r in rows:
        kind = r.kind.removesuffix("_reversal")
        if kind not in ("loyalty", "referral", "redeem"):
            continue
        expire(r.created)
        origin = r.origin or r.reversal_of
        when = created.get(origin, r.created) if origin else r.created
        if kind == "loyalty" and (
            not active or when.astimezone(ZONE).year == at.astimezone(ZONE).year
        ):
            annual += r.amount
        if r.kind == "redeem":
            debt += consume(-r.amount, spent.setdefault(r.id, []))
        elif r.kind == "redeem_reversal":
            left = r.amount
            allocations = spent.get(origin, []) if origin else []
            for index, (lot, used) in enumerate(allocations):
                restored = min(used, left)
                lot.amount += restored
                allocations[index] = (lot, used - restored)
                left -= restored
            if left:
                lots.append(Lot(r.id, left, None, 0, r.revision))
            expire(r.created)
        elif r.amount > 0:
            p = rules.get(r.loyalty_policy) if r.loyalty_policy else None
            lot = Lot(
                r.id,
                r.amount,
                expiry(r.created, p.months) if p else None,
                p.notice if p else 0,
                r.revision,
            )
            lots.append(lot)
            issued[r.id] = lot
        else:
            left = -r.amount
            if origin and origin in issued:
                lot = issued[origin]
                expired = min(left, lot.expired)
                lot.expired -= expired
                left -= expired
                unused = min(left, lot.amount)
                lot.amount -= unused
                left -= unused
            debt += left
        if debt:
            debt = consume(debt, [])
            if debt and r.amount < 0 and active:
                review = r.id
    expire(at)
    terms = active.proposal.rules if active else policies.Rules()
    return Statement(
        active=policies.public(active) if active else None,
        scheduled=scheduled,
        annual=annual,
        tier="Gold"
        if annual >= terms.gold
        else "Silver"
        if annual >= terms.silver
        else "Green",
        expired=sum((l.expired for l in lots), Decimal()),
        balance=sum((l.amount for l in lots), Decimal()) - debt,
        review=None if review in reviewed else review,
        notices=[
            Notice(points=l.amount, expires=l.expires, revision=l.revision)
            for l in lots
            if l.amount and l.expires and l.expires - at <= timedelta(days=l.notice)
        ],
    )


def statement(db: Session, outlet: str, owner: UUID) -> Statement:
    reviewed = set(
        db.scalars(
            select(Audit.target).filter_by(outlet=outlet, action="d09.review_balance")
        )
    )
    return project(
        repo.entries(db, outlet, owner), policies.policies(db, outlet), reviewed, now()
    )


def debts(db: Session, outlet: str) -> list[policies.Debt]:
    versions = policies.policies(db, outlet)
    if not versions:
        return []
    reviewed = set(
        db.scalars(
            select(Audit.target).filter_by(outlet=outlet, action="d09.review_balance")
        )
    )
    grouped: dict[UUID, list[Entry]] = {}
    for r in repo.entries(db, outlet):
        grouped.setdefault(r.owner, []).append(r)
    result = []
    for owner, rows in grouped.items():
        state = project(rows, versions, reviewed, now())
        if state.review:
            result.append(
                policies.Debt(member=owner, entry=state.review, balance=state.balance)
            )
    return result


def check_draw(
    db: Session, outlet: str, owner: UUID, amount: Decimal
) -> policies.Public | None:
    state = statement(db, outlet, owner)
    p = state.active
    if p:
        check(
            p.rules.redeem
            and not state.review
            and amount >= p.rules.minimum
            and amount == int(amount)
        )
    return p
