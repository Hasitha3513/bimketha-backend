"""One verified buyer claim per outlet. Only reviewed claims enter the ledger."""

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import payout, referral
from app.features.governance.audit import record
from app.features.governance.roles import admin
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now
from app.features.orders.models import Order

from . import repository as repo
from .models import Agreement, Entry, ReferralClaim


def award(rules: referral.Rules, partner: Agreement, net: Decimal) -> Decimal:
    from .rewards import money

    if net < rules.minimum:
        return Decimal(0)
    if partner.kind == "referrer":
        return Decimal(rules.points)
    return money(net * rules.rate / 10000)


def reserve(
    db: Session,
    partner: Agreement,
    buyer: UUID | None,
    source: UUID,
    net: Decimal,
    channel: str,
    maker: UUID | None = None,
) -> bool:
    outlet = partner.outlet
    lock(db, "partners:" + outlet)
    config = referral.active(db, outlet)
    if not config:
        # Existing campaigns must never grant a second reward after a managed claim.
        return bool(
            buyer
            and db.scalar(
                select(ReferralClaim.source).filter_by(outlet=outlet, buyer=buyer)
            )
        )
    r = config.proposal.rules
    if not buyer or not (
        r.web if channel == "web" else r.pos and (channel != "sync" or r.offline)
    ):
        return True
    check(partner.owner != buyer and buyer != maker, 403)
    active_account(db, buyer)
    amount = award(r, partner, net)
    if not amount or db.scalar(
        select(ReferralClaim.source).filter_by(outlet=outlet, buyer=buyer)
    ):
        return True
    prior = db.scalar(
        select(Entry.id)
        .join(Order, Order.id == Entry.source)
        .where(
            Entry.outlet == outlet,
            Order.owner == buyer,
            Entry.kind.in_(["commission", "referral"]),
        )
    )
    if prior:
        return True
    payment = payout.active(db, outlet) if partner.kind == "agent" else None
    db.add(
        ReferralClaim(
            source=source,
            outlet=outlet,
            partner=partner.id,
            buyer=buyer,
            channel=channel,
            policy=config.id,
            payout=payment.id if payment else None,
            amount=amount,
            basis=net,
            due=now() + timedelta(days=r.days),
            state="pending",
            maker=maker,
        )
    )
    return True


def linked(db: Session, buyer: UUID, owner: UUID, outlet: str) -> list[str]:
    """Surface review signals without returning private contact details."""
    from app.features.identity.models import Account, IdentityCase

    def mailbox(account: UUID) -> tuple[str, str]:
        local, _, domain = db.get_one(Account, account).email.casefold().partition("@")
        if domain in {"gmail.com", "googlemail.com"}:
            return local.split("+", 1)[0].replace(".", ""), "gmail.com"
        return local, domain

    flags = []
    if mailbox(buyer) == mailbox(owner):
        flags.append("Matching mailbox aliases")
    if db.scalar(
        select(IdentityCase.id)
        .filter_by(outlet=outlet, state="pending")
        .where(IdentityCase.account.in_([buyer, owner]))
    ):
        flags.append("Open identity review")
    return flags


def queue(db: Session, outlet: str) -> list[dict[str, Any]]:
    rows = db.execute(
        select(ReferralClaim, Agreement)
        .join(Agreement, Agreement.id == ReferralClaim.partner)
        .where(
            ReferralClaim.outlet == outlet, ReferralClaim.state.in_(["pending", "held"])
        )
        .order_by(ReferralClaim.due)
    )
    return [
        {
            "source": c.source,
            "partner": a.id,
            "flags": linked(db, c.buyer, a.owner, outlet),
            "basis": c.basis,
            "policy": c.policy,
            "buyer": c.buyer,
            "channel": c.channel,
            "unit": "points" if a.kind == "referrer" else "LKR",
            "amount": c.amount,
            "due": c.due,
            "state": c.state,
        }
        for c, a in rows
    ]


def decide(db: Session, actor: UUID, outlet: str, data: referral.Decision) -> bool:
    from app.features.delivery.models import Shipment
    from app.features.pos.models import Review

    from .rewards import append

    admin(db, actor, outlet)
    lock(db, "outlet:" + outlet)
    lock(db, "partners:" + outlet)
    c = db.scalar(
        select(ReferralClaim)
        .filter_by(source=data.source, outlet=outlet)
        .with_for_update()
    )
    check(c is not None and c.outlet == outlet, 404)
    assert c
    a = db.get_one(Agreement, c.partner)
    check(actor not in (a.owner, c.buyer, c.maker), 403)
    check(c.state == data.state)
    if c.state == "held":
        check(actor != c.reviewer, 403)
    if data.action == "clear":
        from app.features.payments.models import Payment, Refund

        check(now() >= c.due and repo.enabled(db, a) and c.amount > 0)
        active_account(db, c.buyer)
        check(not linked(db, c.buyer, a.owner, outlet) or c.state == "held")
        check(
            not db.scalar(
                select(Entry.id).where(
                    Entry.source == c.source, Entry.kind.in_(["referral", "commission"])
                )
            )
        )
        if c.channel == "web":
            check(
                not db.scalar(
                    select(Refund.id)
                    .join(Payment, Payment.id == Refund.payment_id)
                    .where(
                        Payment.order_id == c.source,
                        Refund.state.not_in(["rejected", "partial"]),
                    )
                )
            )
            check(
                db.get_one(Order, c.source).state == "paid"
                and db.get_one(Shipment, c.source).stage == "delivered"
            )
        else:
            check(
                not db.scalar(
                    select(Review.id)
                    .filter_by(receipt=c.source)
                    .where(Review.state.in_(["pending", "approved"]))
                )
            )
        disputes = [
            p.parent
            for p in repo.proposals(db, outlet, a.owner)
            if p.kind == "dispute" and p.state in ("pending", "approved")
        ]
        check(not disputes)
        append(
            db,
            outlet,
            a.owner,
            c.source,
            "commission" if a.kind == "agent" else "referral",
            c.amount,
            a.version,
            payout_id=c.payout,
        )
        c.state = "cleared"
    elif data.action == "hold":
        check(c.state == "pending")
        c.state = "held"
        c.reviewer = actor

    else:
        c.state = "rejected"
    if data.action != "hold":
        c.reviewer = actor
    record(db, actor, "d13." + data.action, c.source, outlet, data.reason)
    return True


def adjust(
    db: Session, source: UUID, prior: Decimal, credit: Decimal, total: Decimal
) -> None:
    from .rewards import money

    c = db.get(ReferralClaim, source)
    if c and c.state == "cleared" and total <= prior + credit:
        c.state = "reversed"
    if c and c.state in ("pending", "held"):
        c.amount = (
            money(c.amount * (total - prior - credit) / (total - prior))
            if total > prior + credit
            else Decimal()
        )
        if not c.amount:
            c.state = "reversed"
