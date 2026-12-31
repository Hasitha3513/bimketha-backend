"""Reconcile immutable statements against subsequent refunds and payouts."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.features.inventory.commands import check

from . import repository as repo
from .models import Proposal


def fee(db: Session, statement: Proposal) -> Decimal:
    entries = repo.entries(db, statement.outlet, statement.owner)
    # Adjustments from partial exchanges carry origin rather than reversal_of.
    ids = {
        e.id
        for e in entries
        if str(e.id) in statement.snapshot["entries"]
        and e.kind in ("royalty_preview", "franchise_fee")
    }
    return max(
        Decimal(),
        -sum(
            (
                e.amount
                for e in entries
                if e.id in ids or e.reversal_of in ids or e.origin in ids
            ),
            Decimal(),
        ),
    )


def claim_limit(db: Session, statement: Proposal) -> Decimal:
    if statement.snapshot["kind"] == "franchise":
        return fee(db, statement)
    entries = repo.entries(db, statement.outlet, statement.owner)
    # Do not allow a new claim on a prior dispute credit or a withdrawal.
    ids = {
        e.id
        for e in entries
        if str(e.id) in statement.snapshot["entries"]
        and e.kind in ("commission", "agent_fee", "bonus", "monthly_bonus")
    }
    return sum(
        (
            abs(e.amount) if e.id in ids else -abs(e.amount)
            for e in entries
            if e.id in ids or e.reversal_of in ids or e.origin in ids
        ),
        Decimal(),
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
    if statement.snapshot["kind"] == "agent":
        return disputed
    return min(disputed, fee(db, statement)) if disputed else Decimal(0)


def due(db: Session, outlet: str, owner: UUID) -> Decimal:
    rows = repo.proposals(db, outlet, owner)
    net = sum(
        (
            e.amount
            for e in repo.entries(db, outlet, owner)
            if e.kind.removesuffix("_reversal")
            in (
                "turnover",
                "royalty_preview",
                "franchise_payment",
                "franchise_credit",
                "franchise_fee",
            )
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
    from app.features.governance import settlement

    from . import periods

    if settlement.active(db, outlet):
        check(
            not any(
                r.kind == "settle"
                and r.id != exclude
                and r.state in ("pending", "approved")
                for r in rows
            )
        )
        approved = periods.cleared(db, outlet, owner, "franchise") + sum(
            (
                adjustment(db, r, rows)
                for r in rows
                if r.kind == "statement"
                and r.state == "posted"
                and r.snapshot["kind"] == "franchise"
            ),
            Decimal(),
        )
        payable = min(approved, due(db, outlet, owner))
        check(payable > 0)
        return payable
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
