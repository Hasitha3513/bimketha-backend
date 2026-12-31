"""Outlet-bound applications, published profiles and agent activity."""

from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.identity.service import active_account
from app.features.inventory import service as stock
from app.features.inventory.commands import check, now, today
from app.features.orders.models import Order, Quote

from . import repository as repo
from . import settlements
from .models import Agreement, Attribution, Entry, Proposal
from .schemas import (
    AgentSample,
    ContractView,
    FollowUp,
    PartnerApplication,
    PartnerSale,
    Prospect,
    Publication,
    ReturnSample,
    SalesBonus,
    Terms,
)


def application(db: Session, outlet: str, data: Terms) -> Proposal | None:
    if not data.active:
        return None
    candidates = [
        r
        for r in repo.proposals(db, outlet, data.owner)
        if r.kind == "apply"
        and r.snapshot["kind"] == data.kind
        and r.snapshot["version"] == data.version
        and r.state != "rejected"
    ]
    previous = repo.contract(db, outlet, data.owner, data.kind)
    if (
        not candidates
        and not data.application
        and not (previous and previous.terms.get("application"))
    ):
        return None
    check(
        candidates
        and candidates[0].id == data.application
        and candidates[0].state == "posted"
    )
    return candidates[0]


def profile(db: Session, a: Agreement) -> Proposal | None:
    return next(
        (
            r
            for r in repo.proposals(db, a.outlet, a.owner)
            if r.kind == "store"
            and r.state == "posted"
            and r.snapshot["partner"] == str(a.id)
            and r.snapshot["revision"] == a.version
        ),
        None,
    )


def contract_view(db: Session, a: Agreement) -> ContractView:
    view = ContractView.model_validate(a)
    if a.kind == "franchise":
        view.liability = settlements.due(db, a.outlet, a.owner)
    if a.kind == "agent":
        from . import periods

        # Earnings remain liabilities even before the next withdrawal window.
        view.liability = sum(
            (
                e.amount
                for e in repo.entries(db, a.outlet, a.owner)
                if periods.eligible(e, "agent")
            ),
            Decimal(),
        )
    view.territory = a.terms.get("territory", a.outlet)
    if a.kind in ("agent", "referrer"):
        row = profile(db, a)
        view.publication = row.id if row else None
        view.visible = repo.enabled(db, a) and (
            row.snapshot["visible"] if row else not a.terms.get("application")
        )
    return view


def report(db: Session, contracts: list[Agreement]) -> list[PartnerSale]:
    ids = [a.id for a in contracts if repo.enabled(db, a)]
    rows = db.execute(
        select(Attribution, Order, Quote.total)
        .join(Order, Order.id == Attribution.order_id)
        .join(Quote, Quote.id == Order.quote_id)
        .where(Attribution.partner.in_(ids))
        .order_by(Order.created.desc())
    )
    return [
        PartnerSale(
            partner=link.partner,
            order=order.id,
            total=total,
            state=order.state,
            benefit=link.amount,
            created=order.created,
        )
        for link, order, total in rows
    ]


def lead(db: Session, a: Agreement, id: UUID) -> Proposal:
    row = repo.request(db, a.outlet, id)
    check(
        row.kind == "lead"
        and row.owner == a.owner
        and row.snapshot["partner"] == str(a.id),
        403,
    )
    check(row.snapshot["territory"] == a.terms.get("territory", a.outlet))
    latest = next(
        (
            r
            for r in repo.proposals(db, a.outlet, a.owner)
            if r.kind == "follow" and r.parent == id
        ),
        None,
    )
    check(not latest or latest.snapshot["stage"] not in ("won", "lost"))
    return row


def prepare(
    db: Session,
    outlet: str,
    actor: UUID,
    data: PartnerApplication
    | Publication
    | Prospect
    | FollowUp
    | AgentSample
    | ReturnSample
    | SalesBonus,
) -> Proposal:
    snapshot = data.model_dump(mode="json", exclude={"key"})
    rows = repo.proposals(db, outlet, actor)
    if isinstance(data, PartnerApplication):
        current = repo.contract(db, outlet, actor, data.kind)
        check(data.version == (current.version if current else 0))
        check(
            not any(
                r.kind == "apply"
                and r.state != "rejected"
                and r.snapshot["kind"] == data.kind
                and r.snapshot["version"] == data.version
                for r in rows
            )
        )
        return repo.draft(db, outlet, actor, actor, data.action, snapshot)
    if isinstance(data, SalesBonus):
        from app.features.governance import bonus

        check(not bonus.active(db, outlet))
        entry = db.get(Entry, data.commission)
        if not entry or entry.outlet != outlet or entry.kind != "commission":
            raise HTTPException(404)
        repo.active(db, outlet, entry.owner, "agent")
        check(
            data.amount <= entry.amount
            and not any(
                r.kind == "bonus"
                and r.state != "rejected"
                and r.snapshot["commission"] == str(entry.id)
                for r in repo.proposals(db, outlet, entry.owner)
            )
        )
        check(not db.scalar(select(Entry.id).where(Entry.reversal_of == entry.id)))
        return repo.draft(
            db, outlet, actor, entry.owner, "bonus", snapshot, data.amount
        )
    if isinstance(data, Publication):
        agreement = db.get(Agreement, data.partner)
        if (
            not agreement
            or agreement.outlet != outlet
            or agreement.owner != actor
            or agreement.kind not in ("agent", "referrer")
        ):
            raise HTTPException(404)
        check(repo.enabled(db, agreement), 403)
        current_profile = profile(db, agreement)
        check(data.previous == (current_profile.id if current_profile else None))
        snapshot["revision"] = agreement.version
        return repo.draft(db, outlet, actor, actor, "store", snapshot)
    a = repo.active(db, outlet, actor, "agent")
    snapshot.update(
        partner=str(a.id),
        revision=a.version,
        territory=a.terms.get("territory", outlet),
    )
    if isinstance(data, ReturnSample):
        original = repo.request(db, outlet, data.sample)
        check(
            original.kind == "sample"
            and original.owner == actor
            and original.state == "posted"
            and not any(
                r.parent == original.id
                and r.kind == "sample_return"
                and r.state != "rejected"
                for r in rows
            )
        )
        return repo.draft(
            db, outlet, actor, actor, data.action, snapshot, parent=original.id
        )
    if isinstance(data, Prospect):
        check(data.buyer != actor and data.territory == snapshot["territory"], 403)
        active_account(db, data.buyer)
        check(
            not any(
                r.kind == "lead"
                and r.snapshot["buyer"] == str(data.buyer)
                and r.snapshot["territory"] == data.territory
                for r in rows
            )
        )
        parent = None
    else:
        parent = lead(db, a, data.lead).id
        if isinstance(data, AgentSample):
            published_pack(db, outlet, data.slug, data.sku)
            return repo.draft(
                db, outlet, actor, actor, data.action, snapshot, parent=parent
            )
    check(data.due >= today())
    row = repo.draft(db, outlet, actor, actor, data.action, snapshot, parent=parent)
    row.due = data.due
    row.state = "posted"
    row.posted = now()
    return row


def validate(db: Session, row: Proposal, posting: bool, actor: UUID) -> None:
    from . import rewards

    data = row.snapshot
    if row.kind == "apply":
        active_account(db, row.owner)
        current = repo.contract(db, row.outlet, row.owner, data["kind"])
        check(data["version"] == (current.version if current else 0))
        return
    if row.kind == "store":
        agreement = db.get_one(Agreement, UUID(data["partner"]))
        check(repo.enabled(db, agreement) and agreement.version == data["revision"])
        previous = profile(db, agreement)
        check(data["previous"] == (str(previous.id) if previous else None))
        return
    a = repo.active(db, row.outlet, row.owner, "agent")
    if row.kind == "bonus":
        from app.features.governance import bonus

        check(not bonus.active(db, row.outlet))
        entry = db.get_one(Entry, UUID(data["commission"]))
        check(not db.scalar(select(Entry.id).where(Entry.reversal_of == entry.id)))
        if posting:
            rewards.append(
                db,
                row.outlet,
                row.owner,
                entry.source,
                "bonus",
                row.amount,
                entry.revision,
            )
        return
    check(a.version == data["revision"])
    assert row.parent
    if row.kind == "sample":
        lead(db, a, row.parent)
        published_pack(db, row.outlet, data["slug"], data["sku"])
        if posting:
            stock.till_issue(
                db,
                actor,
                row.outlet,
                row.id,
                data["slug"],
                data["sku"],
                data["units"],
                sample=True,
            )
    elif posting:
        stock.till_reverse(db, actor, row.outlet, row.parent, True, sample=True)
