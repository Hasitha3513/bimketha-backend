"""Member-signed credit consent and single-use POS authorizations."""

from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import refunds
from app.features.governance.audit import record
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now

from .models import CreditEvent, Receipt, Review
from .schemas import CreditLine, CreditRequest, Offer, Wallet


def member(r: Receipt) -> UUID:
    check(r.payload.get("member"), 422)
    return UUID(r.payload["member"])


def find(db: Session, outlet: str, kind: str, target: UUID) -> CreditEvent | None:
    return db.scalar(
        select(CreditEvent).filter_by(outlet=outlet, kind=kind, target=target)
    )


def entry(
    db: Session, outlet: str, owner: UUID, kind: str, target: UUID, amount: Decimal
) -> CreditEvent:
    check(amount > 0 and not find(db, outlet, kind, target))
    row = CreditEvent(
        owner=owner, outlet=outlet, kind=kind, target=target, amount=amount, at=now()
    )
    db.add(row)
    db.flush()
    return row


def balance(db: Session, outlet: str, owner: UUID) -> Decimal:
    return sum(
        (
            (-r.amount if r.kind == "spend" else r.amount)
            for r in db.scalars(
                select(CreditEvent)
                .filter_by(owner=owner, outlet=outlet)
                .where(CreditEvent.kind.in_(["issue", "restore", "spend"]))
            )
        ),
        Decimal(),
    )


def read(db: Session, outlet: str, owner: UUID) -> Wallet:
    lock(db, "pos:" + outlet)
    offers = []
    for row in db.scalars(
        select(Review)
        .join(Receipt, Review.receipt == Receipt.id)
        .where(
            Review.outlet == outlet,
            Review.kind == "exchange",
            Review.state.in_(["pending", "approved"]),
            Receipt.payload["member"].astext == str(owner),
        )
    ):
        if row.payload.get("credit") and row.estimate and row.receipt:
            offers.append(
                Offer(
                    review=row.id,
                    receipt=row.receipt,
                    amount=row.estimate["credit"],
                    accepted=bool(find(db, outlet, "consent", row.id)),
                )
            )
    rows = db.scalars(
        select(CreditEvent)
        .filter_by(outlet=outlet, owner=owner)
        .order_by(CreditEvent.at.desc())
        .limit(50)
    )
    return Wallet(
        balance=balance(db, outlet, owner),
        offers=offers,
        history=[CreditLine.model_validate(r) for r in rows],
    )


def authorize(db: Session, outlet: str, owner: UUID, data: CreditRequest) -> CreditLine:
    lock(db, "pos:" + outlet)
    active_account(db, owner)
    policy = refunds.rules(db, outlet)
    check(policy and policy.store_credit and data.amount > 0)
    target = data.review or data.key
    check((data.action == "consent") == bool(data.review), 422)
    old = find(db, outlet, data.action, target)
    if old:
        check(old.owner == owner, 404)
        check(old.amount == data.amount)
        return CreditLine.model_validate(old)
    if data.review:
        r = db.get(Review, data.review)
        check(
            r
            and r.outlet == outlet
            and r.kind == "exchange"
            and r.receipt
            and r.payload.get("credit"),
            404,
        )
        assert r and r.receipt and r.estimate
        check(member(db.get_one(Receipt, r.receipt)) == owner, 404)
        check(
            r.state in ("pending", "approved")
            and data.amount == Decimal(r.estimate["credit"])
        )
    else:
        check(balance(db, outlet, owner) >= data.amount)
    row = entry(db, outlet, owner, data.action, target, data.amount)
    record(db, owner, "credit." + data.action, row.id, outlet)
    return CreditLine.model_validate(row)


def spend(db: Session, outlet: str, owner: UUID, permit: UUID, amount: Decimal) -> None:
    policy = refunds.rules(db, outlet)
    row = db.get(CreditEvent, permit)
    check(
        policy
        and policy.store_credit
        and row
        and row.owner == owner
        and row.outlet == outlet
        and row.kind == "permit",
        403,
    )
    assert row
    check(
        row.amount == amount
        and now() < row.at + timedelta(minutes=10)
        and balance(db, outlet, owner) >= amount
    )
    entry(db, outlet, owner, "spend", permit, amount)
