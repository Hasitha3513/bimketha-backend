"""Straight-line charges and centre-specific budget projections."""

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.finance.models import FinanceEvent
from app.features.inventory.commands import check, today

from . import repository as repo
from .models import WorkItem
from .schemas import Depreciate, OffsetCharge, WorkView


def period(month: str) -> int:
    return int(month[:4]) * 12 + int(month[5:]) - 1


def charge(
    db: Session, outlet: str, actor: UUID, data: Depreciate | OffsetCharge
) -> WorkItem:
    from .operations import create

    source = repo.item(db, outlet, data.item)
    check(source.state == "posted" and source.version == data.version)
    d = source.details
    if isinstance(data, OffsetCharge):
        check(source.kind == "depreciation")
        return create(
            db,
            outlet,
            actor,
            "charge_offset",
            str(source.id),
            {
                "month": d["month"],
                "centre": d["centre"],
                "reversal_of": str(source.id),
                "debit": "Accumulated depreciation",
                "credit": "Depreciation",
            },
            source.amount,
            parent=source.id,
        )
    check(source.kind == "asset")
    rows = repo.items(db, outlet)
    check(not any(r.kind == "correction" and r.parent == source.id for r in rows))
    life = int(Decimal(d["Useful life months"]))
    index = period(data.month) - period(d["month"])
    check(0 <= index < life and data.month <= today().isoformat()[:7], 422)
    prior = [
        r
        for r in rows
        if r.kind == "depreciation"
        and r.parent == source.id
        and r.details["month"] == data.month
        and r.state != "denied"
    ]
    offsets = {
        r.parent for r in rows if r.kind == "charge_offset" and r.state == "posted"
    }
    check(all(r.id in offsets for r in prior))
    basis = source.amount - Decimal(d["Residual value"])

    def elapsed(n: int) -> Decimal:
        return (basis * n / life).quantize(Decimal(".01"), rounding=ROUND_HALF_UP)

    amount = elapsed(index + 1) - elapsed(index)
    check(amount > 0, 422)
    return create(
        db,
        outlet,
        actor,
        "depreciation",
        f"{source.id}/{data.month}/{len(prior) + 1}",
        {
            "month": data.month,
            "centre": d["centre"],
            "debit": "Depreciation",
            "credit": "Accumulated depreciation",
        },
        amount,
        parent=source.id,
    )


def balances(
    db: Session, outlet: str, rows: list[WorkItem], views: list[WorkView]
) -> None:
    from .operations import EXPENSES

    if not any(v.kind == "budget" for v in views):
        return
    actual: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    posted = {str(r.id): r for r in rows if r.state == "posted"}

    def add(row: WorkItem, amount: Decimal) -> None:
        d = row.details
        if "centre" in d and "month" in d:
            actual[d["month"], d["centre"].casefold()] += amount * (
                int(d.get("debit") in EXPENSES) - int(d.get("credit") in EXPENSES)
            )

    for row in posted.values():
        if row.kind == "correction":
            if row.parent and str(row.parent) in posted:
                add(posted[str(row.parent)], -row.amount)
        else:
            add(row, row.amount)
    for event in db.scalars(
        select(FinanceEvent).filter_by(outlet=outlet, action="post")
    ):
        target = posted.get(event.details.get("reversal_of", ""))
        if target:
            add(target, -target.amount)
    for view in views:
        if view.kind == "budget":
            d = view.details
            spent = actual[d["month"], d["centre"].casefold()]
            view.details = {
                **d,
                "Posted spending": format(spent, ".2f"),
                "Remaining budget": format(view.amount - spent, ".2f"),
            }
