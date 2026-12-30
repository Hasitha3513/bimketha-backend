"""Scoped issue and buyer acknowledgement for both quotation workspaces."""

from datetime import date
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, today

from . import repository as repo
from .models import WorkItem
from .schemas import AddressQuote, BuyerQuote, QuoteDecision, Versioned, WorkView


def change(
    db: Session, outlet: str, actor: UUID, data: AddressQuote | QuoteDecision
) -> WorkItem:
    row = repo.item(db, outlet, data.item)
    check(row.kind == "quote" and row.version == data.version and row.origin)
    assert row.origin
    origin = repo.current(db, row.origin)
    check(
        origin.state == "applied"
        and origin.result == row.id
        and origin.outlet == outlet
    )
    if data.action != "reject_quote":
        check(date.fromisoformat(row.details["valid"]) >= today())
    if isinstance(data, AddressQuote):
        check(row.maker == actor, 403)
        check(row.state == "draft")
        check(data.buyer not in (actor, origin.reviewer), 403)
        active_account(db, data.buyer)
        row.recipient = data.buyer
        row.details = {**row.details, "buyer": str(data.buyer), "workflow": origin.code}
        row.state = "addressed"
    elif data.action in ("approve_quote", "reject_quote"):
        check(row.state == "addressed")
        check(actor not in (row.maker, row.recipient), 403)
        if data.action == "reject_quote":
            row.recipient = None
            row.details = {k: v for k, v in row.details.items() if k != "buyer"}
            row.state = "draft"
        else:
            require(db, row.maker, outlet, "manager", area="records")
            row.reviewer = actor
            row.state = "cleared"
    else:
        check(row.maker == actor, 403)
        check(row.state == "cleared" and row.reviewer and row.recipient)
        assert row.reviewer and row.recipient
        active_account(db, row.reviewer)
        require(db, row.reviewer, outlet, *REVIEWERS, area="records")
        active_account(db, row.recipient)
        row.state = "issued"
    row.version += 1
    return row


def public_quote(row: WorkItem) -> BuyerQuote:
    d = row.details
    return BuyerQuote(
        id=row.id,
        version=row.version,
        state=row.state,
        workflow=d["workflow"],
        product=d["Product"],
        sku=d["sku"],
        quantity=d["Quantity"],
        amount=row.amount,
        valid=date.fromisoformat(d["valid"]),
    )


def inbox(db: Session, outlet: str, actor: UUID) -> list[BuyerQuote]:
    return [
        public_quote(r)
        for r in db.scalars(
            select(WorkItem)
            .filter_by(outlet=outlet, recipient=actor, kind="quote")
            .where(WorkItem.state.in_(("issued", "received")))
            .order_by(WorkItem.id)
        )
    ]


def receive(
    db: Session, outlet: str, actor: UUID, item: UUID, data: Versioned
) -> BuyerQuote:
    cmd, old = repo.begin(db, actor, outlet, "receive_quote", data, item)
    row = repo.item(db, outlet, item)
    check(
        row.kind == "quote"
        and row.recipient == actor
        and row.state in ("issued", "received"),
        404,
    )
    if old:
        return public_quote(row)
    check(row.version == data.version and row.state == "issued")
    row.state = "received"
    row.version += 1
    repo.finish(db, actor, cmd, WorkView.model_validate(row))
    return public_quote(row)
