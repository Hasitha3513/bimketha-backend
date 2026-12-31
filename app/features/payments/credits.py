from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.finance.service import invoice
from app.features.inventory.commands import check
from app.features.inventory.service import release_units
from app.features.orders.models import Order, Quote
from app.features.orders.schemas import QuoteView

from .models import Payment, Refund


def posted(db: Session, p: Payment) -> list[Refund]:
    return list(
        db.scalars(
            select(Refund)
            .filter_by(payment_id=p.id, state="partial")
            .order_by(Refund.created)
        )
    )


def remaining(db: Session, p: Payment) -> Decimal:
    return p.amount - sum((r.amount or Decimal() for r in posted(db, p)), Decimal())


def amount(db: Session, p: Payment, line: int | None, units: int | None) -> Decimal:
    balance = remaining(db, p)
    if line is None:
        return balance
    assert units
    snapshot = invoice(db, p.id).snapshot
    check(0 <= line < len(snapshot.lines), 422)
    item = snapshot.lines[line]
    check(not snapshot.saving or item.coupon_share is not None)
    prior = posted(db, p)
    used = sum(r.units or 0 for r in prior if r.line == line)
    check(
        used + units <= item.units
        and sum(r.units or 0 for r in prior) + units
        < sum(x.units for x in snapshot.lines)
    )
    base = (
        item.breakdown.due
        if item.breakdown
        else item.subtotal - (item.coupon_share or Decimal()) + item.tax
    )

    def portion(n: int) -> Decimal:
        return (base * n / item.units).quantize(Decimal(".01"))

    due = portion(used + units) - portion(used)
    check(0 < due < balance)
    return due


def release(db: Session, actor: UUID, p: Payment, r: Refund) -> None:
    assert r.line is not None and r.units
    check(r.amount == amount(db, p, r.line, r.units))
    item = invoice(db, p.id).snapshot.lines[r.line]
    release_units(
        db, actor, p.outlet, p.order_id, item.product, item.sku, r.units, r.id
    )


def eligible_spend(db: Session, order: Order, net: Decimal) -> Decimal:
    """Only merchandise remaining at handover qualifies, after coupon and line credits."""
    q = QuoteView.model_validate(db.get_one(Quote, order.quote_id))
    merchandise = sum((line.subtotal for line in q.lines), Decimal()) - (
        q.saving or Decimal()
    )
    if q.lines[0].breakdown:
        merchandise = sum((i.breakdown.net for i in q.lines if i.breakdown), Decimal())
    paid = db.scalar(select(Payment).filter_by(order_id=order.id, state="paid"))
    if paid:
        for refund in posted(db, paid):
            if refund.line is not None and refund.units:
                line = q.lines[refund.line]
                if line.breakdown:
                    merchandise -= (refund.amount or Decimal()) - (
                        refund.tax_credit or Decimal()
                    )
                    continue
                merchandise -= (
                    (line.subtotal - (line.coupon_share or Decimal()))
                    * refund.units
                    / line.units
                ).quantize(Decimal(".01"))
    return max(Decimal(), min(net, merchandise))


def tax_credit(
    db: Session, p: Payment, line: int | None, units: int | None
) -> Decimal | None:
    items = invoice(db, p.id).snapshot.lines
    if not any(i.breakdown for i in items):
        return None
    prior = posted(db, p)
    if line is None:
        return sum((i.tax for i in items), Decimal()) - sum(
            (r.tax_credit or Decimal() for r in prior), Decimal()
        )
    item = items[line]
    assert units and item.breakdown
    rounding = item.breakdown.rounding
    used = sum(r.units or 0 for r in prior if r.line == line)

    def portion(n: int) -> Decimal:
        return (item.tax * n / item.units).quantize(
            Decimal(".01"),
            "ROUND_HALF_UP" if rounding == "half_up" else "ROUND_HALF_EVEN",
        )

    return portion(used + units) - portion(used)
