"""Reconcile immutable statements against subsequent refunds and payouts."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.features.inventory.commands import check

from . import repository as repo
from .models import Proposal


def fee(db: Session, statement: Proposal) -> Decimal:
    entries = repo.entries(db, statement.outlet, statement.owner)
    reversed_ids = {e.reversal_of for e in entries if e.reversal_of}
    return sum(
        (
            -e.amount
            for e in entries
            if str(e.id) in statement.snapshot["entries"]
            and e.kind == "royalty_preview"
            and e.id not in reversed_ids
        ),
        Decimal(0),
    )


def adjustment(db: Session, statement: Proposal, requests: list[Proposal]) -> Decimal:
    disputed = sum(
        (
            r.amount
            for r in requests
            if r.parent == statement.id and r.kind == "dispute" and r.state == "posted"
        ),
        Decimal(0),
    )
    return min(disputed, fee(db, statement)) if disputed else Decimal(0)


def due(db: Session, outlet: str, owner: UUID) -> Decimal:
    rows = repo.proposals(db, outlet, owner)
    net = sum(
        (
            e.amount
            for e in repo.entries(db, outlet, owner)
            if e.kind.removesuffix("_reversal")
            in ("turnover", "royalty_preview", "franchise_payment")
        ),
        Decimal(0),
    )
    return net + sum(
        (
            adjustment(db, r, rows)
            for r in rows
            if r.kind == "statement"
            and r.state == "posted"
            and r.snapshot["kind"] == "franchise"
        ),
        Decimal(0),
    )


def amount(
    db: Session, outlet: str, owner: UUID, exclude: UUID | None = None
) -> Decimal:
    repo.active(db, outlet, owner, "franchise")
    rows = repo.proposals(db, outlet, owner)
    check(
        not any(
            r.kind in ("settle", "dispute")
            and r.id != exclude
            and r.state in ("pending", "approved")
            for r in rows
        )
    )
    covered = {
        key
        for r in rows
        if r.kind == "statement"
        and r.state == "posted"
        and r.snapshot["kind"] == "franchise"
        for key in r.snapshot["entries"]
    }
    check(
        all(
            str(e.id) in covered
            for e in repo.entries(db, outlet, owner)
            if e.kind.removesuffix("_reversal") in ("turnover", "royalty_preview")
        )
    )
    balance = due(db, outlet, owner)
    check(balance > 0)
    return balance
