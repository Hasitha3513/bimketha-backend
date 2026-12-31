"""Settlement cutoffs and reconciled value. Unreported debits reduce spending immediately."""

from calendar import monthrange
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID
from zoneinfo import ZoneInfo

from sqlalchemy.orm import Session

from app.features.governance import settlement as policy
from app.features.inventory.commands import check, now

from . import repository as repo
from .models import Entry, Proposal

ZONE = ZoneInfo("Asia/Colombo")
KINDS = {
    "agent": {
        "commission",
        "bonus",
        "monthly_bonus",
        "withdraw",
        "agent_fee",
        "agent_credit",
    },
    "franchise": {
        "turnover",
        "royalty_preview",
        "franchise_payment",
        "franchise_fee",
        "franchise_credit",
    },
}


def end(day: date, cycle: str) -> date:
    if cycle == "weekly":
        return day + timedelta(days=6 - day.weekday())
    if cycle == "monthly":
        return day.replace(day=monthrange(day.year, day.month)[1])
    return day


def local(at: datetime) -> date:
    return at.astimezone(ZONE).date()


def today() -> date:
    return local(now())


def eligible(e: Entry, kind: str) -> bool:
    return e.kind.removesuffix("_reversal") in KINDS[kind]


def covered(requests: list[Proposal], kind: str) -> set[str]:
    return {
        key
        for r in requests
        if r.kind == "statement" and r.state == "posted" and r.snapshot["kind"] == kind
        for key in r.snapshot["entries"]
    }


def cleared(db: Session, outlet: str, owner: UUID, kind: str) -> Decimal:
    entries = repo.entries(db, outlet, owner)
    ids = covered(repo.proposals(db, outlet, owner), kind)
    return sum(
        (
            e.amount
            for e in entries
            if eligible(e, kind)
            and (str(e.id) in ids or (e.amount < 0 and e.kind != "royalty_preview"))
        ),
        Decimal(),
    )


def build(
    db: Session, outlet: str, owner: UUID, kind: str, p: policy.Revision
) -> tuple[dict[str, Any], Decimal]:
    requests = repo.proposals(db, outlet, owner)
    used = covered(requests, kind)
    rules = p.proposal.rules
    cycle = rules.agent if kind == "agent" else rules.franchise
    entries = [e for e in repo.entries(db, outlet, owner) if eligible(e, kind)]
    open_lines = [e for e in entries if str(e.id) not in used]
    check(open_lines)
    cutoff = end(local(open_lines[0].created), cycle)
    check(cutoff < today())
    lines = [e for e in open_lines if local(e.created) <= cutoff]
    opening = sum((e.amount for e in entries if str(e.id) in used), Decimal())
    if kind == "franchise":
        from .settlements import adjustment

        opening += sum(
            (
                adjustment(db, r, requests)
                for r in requests
                if r.kind == "statement"
                and r.state == "posted"
                and r.snapshot["kind"] == kind
            ),
            Decimal(),
        )
    held = sum(
        (
            r.amount
            for r in requests
            if r.kind == "dispute"
            and r.state in ("approved", "pending")
            and any(s.id == r.parent and s.snapshot["kind"] == kind for s in requests)
        ),
        Decimal(),
    )
    net = sum((e.amount for e in lines), Decimal())
    return {
        "version": p.version,
        "cycle": cycle,
        "through": cutoff.isoformat(),
        "kind": kind,
        "days": rules.dispute_days,
        "escalate": str(rules.escalate),
        "opening": str(opening),
        "closing": str(opening + net),
        "unresolved": str(held),
        "entries": [str(e.id) for e in lines],
        "lines": [
            {
                "type": e.kind,
                "amount": str(e.amount),
                "source": str(e.source),
                "date": local(e.created).isoformat(),
            }
            for e in lines
        ],
    }, net
