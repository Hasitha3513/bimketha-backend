from datetime import datetime, timedelta
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance import wholesale as policy
from app.features.inventory.commands import check, now, today

from . import repository as repo
from .models import Agreement, CreditNotice, Proposal
from .schemas import Aging, Allocate, Commitment, CreditView, InvoiceRequest, TradeOffer


def credit(db: Session, a: Agreement) -> CreditView:
    from .wholesale import facility

    rows = repo.proposals(db, a.outlet, a.owner)
    config = policy.active(db, a.outlet)
    rules = config.proposal.rules if config else policy.Rules()
    notices: dict[UUID, list[str]] = {}
    for n in db.scalars(
        select(CreditNotice)
        .join(Proposal, Proposal.id == CreditNotice.invoice)
        .filter(Proposal.outlet == a.outlet, Proposal.owner == a.owner)
        .order_by(CreditNotice.day.desc())
    ):
        notices.setdefault(n.invoice, []).append(
            f"{n.day} · {n.event} · LKR {n.amount}"
        )

    converted = {
        r.parent
        for r in rows
        if r.kind in ("invoice", "cancel") and r.state == "posted"
    }
    committed = sum(
        (
            r.amount
            for r in rows
            if r.kind == "commit"
            and not r.snapshot.get("prepaid")
            and r.state != "rejected"
            and r.id not in converted
        ),
        Decimal(0),
    )
    payments: dict[UUID, Decimal] = {}
    for payment in rows:
        if (
            payment.kind in ("payment", "credit_writeoff")
            and payment.state == "posted"
            and payment.parent
        ):
            payments[payment.parent] = (
                payments.get(payment.parent, Decimal(0)) + payment.amount
            )
    ages = []
    for r in rows:
        if r.kind == "invoice" and r.state == "posted" and r.due:
            paid = payments.get(r.id, Decimal(0))
            if paid < r.amount and not r.snapshot.get("prepaid"):
                days = (today() - r.due).days
                ages.append(
                    Aging(
                        invoice=r.id,
                        bucket=bucket(days),
                        notices=notices.get(r.id, []),
                        reminder=alert(days, rules) if config else None,
                        due=r.due,
                        outstanding=r.amount - paid,
                        days_overdue=max(0, (today() - r.due).days),
                    )
                )
    limit = Decimal(a.terms["credit"])
    days_limit = int(a.terms["days"])
    if config:
        grant = facility(rows, a)
        limit = (
            min(limit, Decimal(rules.ceiling), repo.request(db, a.outlet, grant).amount)
            if grant and rules.enabled and repo.enabled(db, a)
            else Decimal()
        )
        days_limit = min(days_limit, rules.days)
    outstanding = sum((x.outstanding for x in ages), Decimal(0))
    return CreditView(
        owner=a.owner,
        controlled=bool(config),
        days=days_limit,
        partial=not config or rules.partial,
        blocked=bool(
            config
            and (
                not limit
                or any(x.days_overdue for x in ages)
                or limit < committed + outstanding
            )
        ),
        review_due=bool(
            config and any(x.days_overdue >= rules.review_days for x in ages)
        ),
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
        view = credit(db, a)
        terms: dict[str, object] = {}
        if view.controlled:
            terms = authorize(db, a, data, amount, view)
        else:
            check(not data.prepaid and amount <= view.remaining)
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
                    r.parent == offer.id
                    and r.kind == "commit"
                    and r.state != "rejected"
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
                **terms,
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
        if r.parent == parent.id
        and r.state != "rejected"
        and r.kind in ("invoice", "cancel", "payment", "credit_writeoff")
    ]
    if isinstance(data, Allocate):
        config = policy.active(db, outlet)
        if config and not config.proposal.rules.partial:
            check(data.amount == parent.amount - sum(r.amount for r in children))
        check(
            parent.kind == "invoice"
            and not parent.snapshot.get("prepaid")
            and data.amount + sum(r.amount for r in children) <= parent.amount
        )
        amount = data.amount
    else:
        check(
            parent.kind == "commit"
            and not children
            and not (parent.snapshot.get("prepaid") and data.action == "cancel")
        )
        amount = parent.amount
    return repo.draft(
        db,
        outlet,
        actor,
        parent.owner,
        data.action,
        {"reason": data.reason, "prepaid": True}
        if parent.snapshot.get("prepaid")
        else {"reason": data.reason},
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
        check(a.version == row.snapshot["revision"])
        validate_reservation(db, a, row)
        published_pack(db, row.outlet, a.terms["slug"], a.terms["sku"])
    elif row.kind == "invoice":
        assert row.parent
        parent = repo.request(db, row.outlet, row.parent)
        repo.active(db, row.outlet, row.owner, "trade")
        row.due = today() + timedelta(
            days=parent.snapshot.get("net_days", parent.snapshot["terms"]["days"])
        )
    elif row.kind == "payment":
        config = policy.active(db, row.outlet)
        if config and not config.proposal.rules.partial:
            assert row.parent
            invoice = repo.request(db, row.outlet, row.parent)
            paid = sum(
                r.amount
                for r in repo.proposals(db, row.outlet, row.owner)
                if r.parent == invoice.id and r.state == "posted"
            )
            check(row.amount + paid == invoice.amount)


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


def bucket(days: int) -> str:
    if days <= 0:
        return "current"
    if days <= 30:
        return "1–30"
    if days <= 60:
        return "31–60"
    if days <= 90:
        return "61–90"
    return "90+"


def alert(days: int, rules: policy.Rules) -> str | None:
    if days > 0:
        return "Overdue · Finance review"
    if days == 0:
        return "Due today"
    if -days <= rules.reminder:
        return "Due soon"
    return None


def authorize(
    db: Session, a: Agreement, data: Commitment, amount: Decimal, view: CreditView
) -> dict[str, object]:
    config = policy.active(db, a.outlet)
    assert config
    scope: dict[str, object] = {"policy": config.version, "net_days": view.days}
    if not data.prepaid and not view.blocked and amount <= view.remaining:
        return scope
    check(data.quote)
    kind = "credit_prepay" if data.prepaid else "credit_override"
    match = next(
        (
            r
            for r in repo.proposals(db, a.outlet, a.owner)
            if r.kind == kind
            and r.state == "posted"
            and r.parent == data.quote
            and r.amount == amount
            and r.snapshot["revision"] == a.version
            and r.snapshot["policy"] == config.version
        ),
        None,
    )
    check(match)
    assert match
    if data.prepaid:
        scope["prepaid"] = True
        scope["net_days"] = 0
    else:
        expires = (match.posted or match.created) + timedelta(
            hours=config.proposal.rules.hours
        )
        check(
            config.proposal.rules.enabled
            and config.proposal.rules.overrides
            and view.limit > 0
            and expires > now()
        )
        scope["override"] = expires.isoformat()
    scope["authorization"] = str(match.id)
    return scope


def validate_reservation(db: Session, a: Agreement, row: Proposal) -> None:
    config = policy.active(db, a.outlet)
    if not config:
        check(credit(db, a).remaining >= 0)
        return
    check(row.snapshot.get("policy") == config.version)
    if row.snapshot.get("prepaid"):
        return
    view = credit(db, a)
    if row.snapshot.get("override"):
        check(
            view.limit > 0 and now() < datetime.fromisoformat(row.snapshot["override"])
        )
    else:
        check(not view.blocked and view.remaining >= 0)


def remind(db: Session, outlet: str | None = None) -> bool:
    """Store an inbox entry once per invoice and review period."""
    from app.features.inventory.commands import lock

    q = (
        select(Agreement)
        .filter_by(kind="trade")
        .order_by(Agreement.outlet, Agreement.id)
    )
    if outlet:
        q = q.filter_by(outlet=outlet)
    for account in db.scalars(q):
        config = policy.active(db, account.outlet)
        if not config:
            continue
        lock(db, "partners:" + account.outlet)
        review = config.proposal.rules.review_days
        for line in credit(db, account).aging:
            if not line.reminder:
                continue
            day = line.due
            if line.days_overdue:
                day += timedelta(days=1 + (line.days_overdue - 1) // review * review)
            key = (line.invoice, line.reminder, day)
            if not db.get(CreditNotice, key):
                db.add(
                    CreditNotice(
                        invoice=line.invoice,
                        event=line.reminder,
                        day=day,
                        amount=line.outstanding,
                        created=now(),
                    )
                )
                return True
    return False
