from datetime import timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.inventory.commands import check, today

from . import repository as repo
from .models import Agreement, Proposal
from .schemas import Aging, Allocate, Commitment, CreditView, InvoiceRequest, TradeOffer


def credit(db: Session, a: Agreement) -> CreditView:
    rows = repo.proposals(db, a.outlet, a.owner)
    converted = {
        r.parent
        for r in rows
        if r.kind in ("invoice", "cancel") and r.state == "posted"
    }
    committed = sum(
        (
            r.amount
            for r in rows
            if r.kind == "commit" and r.state != "rejected" and r.id not in converted
        ),
        Decimal(0),
    )
    payments: dict[UUID, Decimal] = {}
    for payment in rows:
        if payment.kind == "payment" and payment.state == "posted" and payment.parent:
            payments[payment.parent] = (
                payments.get(payment.parent, Decimal(0)) + payment.amount
            )
    ages = []
    for r in rows:
        if r.kind == "invoice" and r.state == "posted" and r.due:
            paid = payments.get(r.id, Decimal(0))
            if paid < r.amount:
                ages.append(
                    Aging(
                        invoice=r.id,
                        due=r.due,
                        outstanding=r.amount - paid,
                        days_overdue=max(0, (today() - r.due).days),
                    )
                )
    limit = Decimal(a.terms["credit"])
    outstanding = sum((x.outstanding for x in ages), Decimal(0))
    return CreditView(
        owner=a.owner,
        limit=limit,
        committed=committed,
        outstanding=outstanding,
        remaining=limit - committed - outstanding,
        aging=ages,
    )


def prepare(
    db: Session, outlet: str, actor: UUID, data: Commitment | InvoiceRequest | Allocate
) -> Proposal:
    if isinstance(data, Commitment):
        a = repo.active(db, outlet, actor, "trade")
        check(data.version == a.version and data.units >= a.terms["minimum"])
        published_pack(db, outlet, a.terms["slug"], a.terms["sku"])
        amount = Decimal(a.terms["price"]) * data.units
        check(amount <= credit(db, a).remaining)
        check(data.quote or not a.terms.get("application"))
        if data.quote:
            offer = repo.request(db, outlet, data.quote)
            check(
                offer.kind == "quote"
                and offer.owner == actor
                and offer.state == "posted"
                and offer.due
                and offer.due >= today()
                and offer.snapshot["revision"] == a.version
                and offer.snapshot["units"] == data.units
                and amount == offer.amount
            )
            check(
                not any(
                    r.parent == offer.id and r.state != "rejected"
                    for r in repo.proposals(db, outlet, actor)
                )
            )
        return repo.draft(
            db,
            outlet,
            actor,
            actor,
            "commit",
            {
                "terms": a.terms,
                "partner": str(a.id),
                "territory": a.terms.get("territory", outlet),
                "units": data.units,
                "revision": a.version,
                "reason": data.reason,
            },
            amount,
            data.quote,
        )
    parent = repo.request(
        db, outlet, data.invoice if isinstance(data, Allocate) else data.commitment
    )
    check(parent.state == "posted")
    children = [
        r
        for r in repo.proposals(db, outlet, parent.owner)
        if r.parent == parent.id and r.state != "rejected"
    ]
    if isinstance(data, Allocate):
        check(
            parent.kind == "invoice"
            and data.amount + sum(r.amount for r in children) <= parent.amount
        )
        amount = data.amount
    else:
        check(parent.kind == "commit" and not children)
        amount = parent.amount
    return repo.draft(
        db,
        outlet,
        actor,
        parent.owner,
        data.action,
        {"reason": data.reason},
        amount,
        parent.id,
    )


def validate(db: Session, row: Proposal) -> None:
    if row.kind == "quote":
        a = repo.active(db, row.outlet, row.owner, "trade")
        check(a.version == row.snapshot["revision"] and row.due and row.due >= today())
        published_pack(db, row.outlet, a.terms["slug"], a.terms["sku"])
    elif row.kind == "commit":
        if row.parent:
            offer = repo.request(db, row.outlet, row.parent)
            check(offer.due and offer.due >= today())
        a = repo.active(db, row.outlet, row.owner, "trade")
        check(a.version == row.snapshot["revision"] and credit(db, a).remaining >= 0)
        published_pack(db, row.outlet, a.terms["slug"], a.terms["sku"])
    elif row.kind == "invoice":
        assert row.parent
        parent = repo.request(db, row.outlet, row.parent)
        repo.active(db, row.outlet, row.owner, "trade")
        row.due = today() + timedelta(days=parent.snapshot["terms"]["days"])


def quote(db: Session, outlet: str, actor: UUID, data: TradeOffer) -> Proposal:
    a = repo.active(db, outlet, actor, "trade")
    check(data.territory == a.terms.get("territory", outlet), 403)
    check(
        a.version == data.version
        and data.units >= a.terms["minimum"]
        and today() <= data.expires <= a.ends
    )
    published_pack(db, outlet, a.terms["slug"], a.terms["sku"])
    row = repo.draft(
        db,
        outlet,
        actor,
        actor,
        "quote",
        {
            "terms": a.terms,
            "revision": a.version,
            "partner": str(a.id),
            "territory": data.territory,
            "units": data.units,
            "reason": data.reason,
        },
        Decimal(a.terms["price"]) * data.units,
    )
    row.due = data.expires
    return row
