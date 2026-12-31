from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.features.delivery.planning import before_pick
from app.features.finance import service as finance
from app.features.governance import refunds
from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, now
from app.features.orders import service as orders
from app.features.orders.schemas import QuoteView

from . import credits
from . import repository as repo
from .models import Callback, Payment, Refund
from .sandbox import simulate
from .schemas import (
    EventView,
    Intent,
    PaymentView,
    ProviderEvent,
    Receipt,
    RefundRequest,
    RefundView,
    Review,
)


def view(db: Session, p: Payment) -> PaymentView:
    refund = db.scalar(
        select(Refund)
        .where(Refund.payment_id == p.id)
        .order_by(Refund.created.desc())
        .limit(1)
    )
    return render(p, refund, credits.posted(db, p))


def render(p: Payment, refund: Refund | None, adjustments: list[Refund]) -> PaymentView:
    result = PaymentView.model_validate(p)
    result.adjustments = [RefundView.model_validate(r) for r in adjustments]
    if refund:
        result.refund = RefundView.model_validate(refund)
    return result


def own(db: Session, actor: UUID, id: UUID, write: bool = False) -> Payment:
    stmt = select(Payment).where(Payment.owner == actor, Payment.id == id)
    p = db.scalar(stmt.with_for_update() if write else stmt)
    if not p:
        raise HTTPException(404)
    return p


def history(db: Session, actor: UUID, outlet: str | None = None) -> list[PaymentView]:
    if outlet:
        require(db, actor, outlet, *REVIEWERS, area="payments")
    scope = Payment.outlet == outlet if outlet else Payment.owner == actor
    adjustments: dict[UUID, list[Refund]] = {}
    for credit in db.scalars(
        select(Refund)
        .join(Payment, Payment.id == Refund.payment_id)
        .where(scope, Refund.state == "partial")
        .order_by(Refund.created)
    ):
        adjustments.setdefault(credit.payment_id, []).append(credit)
    return [
        render(p, r, adjustments.get(p.id, []))
        for p, r in repo.history(db, actor, outlet)
    ]


def events(db: Session, actor: UUID, outlet: str) -> list[EventView]:
    require(db, actor, outlet, *REVIEWERS, area="payments")
    return [
        EventView.model_validate(e, from_attributes=True)
        for e in repo.events(db, outlet)
    ]


def start(db: Session, actor: UUID, data: Intent) -> PaymentView:
    from app.features.inventory.commands import lock

    lock(db, "payment-intent:" + str(actor) + ":" + str(data.key))
    old = db.scalar(
        select(Payment).where(Payment.owner == actor, Payment.key == data.key)
    )
    if old:
        check(all(getattr(old, k) == v for k, v in data.model_dump().items()))
        return view(db, old)
    row, q = orders.payment_order(db, data.order_id)
    check(row.owner == actor, 404)
    check(row.state == "pending" and row.expires > now() and q.total > 0)
    frozen = QuoteView.model_validate(q).options
    if frozen and frozen.delivery_terms:
        check(frozen.selected.cod == (data.method == "cod"))
    p = db.scalar(
        insert(Payment)
        .values(
            id=uuid4(),
            owner=actor,
            outlet=q.outlet,
            amount=q.total,
            created=now(),
            state="pending",
            **data.model_dump(),
        )
        .on_conflict_do_nothing()
        .returning(Payment)
    )
    if not p:
        raise HTTPException(409)
    if p.method == "cod":
        from app.features.delivery.models import Shipment
        from app.features.inventory.service import retain_paid_order

        shipment = db.get_one(Shipment, p.order_id)
        check(shipment.desk in (None, p.outlet), 422)
        check(retain_paid_order(db, actor, p.outlet, p.order_id))
        row.state = "cod"
        orders.emit(db, row, q)
    if p.method == "transfer" and p.receipt_total != p.amount:
        finance.discrepancy(db, p.outlet, actor, "receipt_mismatch", p.id)
    record(db, actor, "payment.intent", p.id, p.outlet, p.method)
    return view(db, p)


def settle(db: Session, p: Payment, reference: UUID, actor: UUID) -> None:
    order, q = orders.payment_order(db, p.order_id)
    check(order.owner == p.owner and q.total == p.amount and q.outlet == p.outlet)
    if not orders.mark_paid(db, order, q):
        p.state = "late"
        finance.discrepancy(db, p.outlet, actor, "unavailable_order", reference)
        return
    finance.capture(db, p.id, p.order_id, p.method, QuoteView.model_validate(q))
    p.state = "paid"


def simulation(db: Session, actor: UUID, id: UUID) -> Receipt:
    return callback(db, simulate(own(db, actor, id)))


def callback(db: Session, event: ProviderEvent) -> Receipt:
    prior = repo.prior_callback(db, event.id)
    if prior:
        check(ProviderEvent.model_validate(prior, from_attributes=True) == event)
        return Receipt(result=prior.result)
    p = db.scalar(
        select(Payment)
        .where(Payment.id == event.payment_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if not p:
        raise HTTPException(404)
    check(p.method == "sandbox")
    if (
        event.order_id != p.order_id
        or event.currency != "LKR"
        or event.amount != p.amount
    ):
        result = "mismatch"
        finance.discrepancy(db, p.outlet, p.owner, result, event.id)
    elif p.state != "pending":
        result = "ignored"
        if event.outcome == "success" and p.state == "failed":
            result = "late"
            finance.discrepancy(db, p.outlet, p.owner, result, event.id)
    elif event.outcome == "failed":
        result = p.state = "failed"
    else:
        settle(db, p, event.id, p.owner)
        result = p.state
    db.add(Callback(**event.model_dump(), received=now(), result=result))
    record(db, p.owner, "sandbox.callback." + result, p.id, p.outlet, str(event.id))
    return Receipt(result=result)


def refund(db: Session, actor: UUID, id: UUID, data: RefundRequest) -> RefundView:
    p = own(db, actor, id, True)
    old = db.scalar(select(Refund).where(Refund.owner == actor, Refund.key == data.key))
    if old:
        check(
            old.payment_id == id
            and data.reason == old.reason
            and (data.line, data.units) == (old.line, old.units)
        )
        return RefundView.model_validate(old)
    check(
        p.state == "paid"
        and before_pick(db, p.order_id)
        and not db.scalar(
            select(Refund.id).where(
                Refund.payment_id == id, Refund.state.not_in(["rejected", "partial"])
            )
        )
    )
    refunds.check_case(db, p.outlet, "partial" if data.line is not None else "full")
    row = Refund(
        amount=credits.amount(db, p, data.line, data.units),
        tax_credit=credits.tax_credit(db, p, data.line, data.units),
        id=uuid4(),
        payment_id=p.id,
        owner=actor,
        state="pending",
        created=now(),
        **data.model_dump(),
    )
    db.add(row)
    record(db, actor, "refund.request", row.id, p.outlet, data.reason)
    return RefundView.model_validate(row)


def review(
    db: Session, actor: UUID, outlet: str, id: UUID, data: Review
) -> PaymentView:
    require(db, actor, outlet, *REVIEWERS, area="payments", action="review")
    p = db.scalar(
        select(Payment)
        .where(Payment.id == id, Payment.outlet == outlet)
        .with_for_update()
    )
    if not p:
        raise HTTPException(404)
    check(p.owner != actor, 403)
    action = data.action
    target: Payment | Refund = p
    if action.endswith("_refund"):
        check(data.refund_id is not None, 422)
        r = db.scalar(
            select(Refund)
            .where(Refund.payment_id == id, Refund.id == data.refund_id)
            .with_for_update()
        )
        if not r:
            raise HTTPException(404)
        target = r
        if action.startswith("approve"):
            refunds.check_case(db, outlet, "partial" if r.line is not None else "full")
            refunds.limit(
                db,
                actor,
                outlet,
                r.amount if r.amount is not None else p.amount,
                p.amount - credits.remaining(db, p),
            )
    else:
        check(data.refund_id is None and p.method not in ("sandbox", "cod"))
    if action.startswith("post"):
        if target.state in ("paid", "refunded", "late", "partial"):
            return view(db, p)
        check(target.state == "approved")
        assert target.reviewer
        active_account(db, target.reviewer)
        require(
            db, target.reviewer, outlet, *REVIEWERS, area="payments", action="review"
        )
        if isinstance(target, Refund):
            refunds.check_case(
                db, outlet, "partial" if target.line is not None else "full"
            )
            refunds.limit(
                db,
                target.reviewer,
                outlet,
                target.amount if target.amount is not None else p.amount,
                p.amount - credits.remaining(db, p),
            )
            refunds.proof(db, actor, outlet, target.id, data.reference)
            check(p.state == "paid")
            row, q = orders.payment_order(db, p.order_id)
            check(before_pick(db, p.order_id))
            if target.line is not None:
                credits.release(db, actor, p, target)
                finance.reverse(db, p.id, target.amount, target.id)
                target.state = "partial"
            else:
                orders.mark_refunded(db, row, q, target.reason)
                finance.reverse(db, p.id)
                target.state = p.state = "refunded"
        else:
            if p.method == "transfer":
                check(p.evidence and p.receipt_total == p.amount)
            settle(db, p, p.id, actor)
    else:
        state = "approved" if action.startswith("approve") else "rejected"
        if target.state == state and target.reviewer == actor:
            return view(db, p)
        # A prior-version transfer approval has no slip. Allow a new submission.
        check(
            target.state == "pending"
            or (
                target is p
                and p.method == "transfer"
                and not p.evidence
                and p.state == "approved"
                and state == "rejected"
            )
        )
        if state == "approved" and target is p and p.method == "transfer":
            check(p.evidence and p.receipt_total == p.amount)
        target.state = state
        target.reviewer = actor
    record(db, actor, "payment." + action, target.id, outlet, data.reason)
    return view(db, p)


def fulfillment_payment(db: Session, order: UUID) -> Payment:
    p = db.scalar(
        select(Payment)
        .where(
            Payment.order_id == order,
            (Payment.state == "paid")
            | ((Payment.method == "cod") & (Payment.state == "pending")),
        )
        .with_for_update()
    )
    if not p:
        raise HTTPException(409)
    check(
        not db.scalar(
            select(Refund.id).where(
                Refund.payment_id == p.id, Refund.state.not_in(["rejected", "partial"])
            )
        )
    )
    return p


def refund_return(
    db: Session, p: Payment, actor: UUID, reviewer: UUID, reason: str
) -> None:
    check(p.state == "paid" and actor != p.owner and reviewer != p.owner)
    row, q = orders.payment_order(db, p.order_id)
    finance.recognize(
        db, p.outlet, actor, p.order_id, credits.remaining(db, p), returned=True
    )
    orders.mark_refunded(db, row, q, reason, returned=True)
    finance.reverse(db, p.id)
    p.state = "refunded"
    refund = Refund(
        amount=credits.remaining(db, p),
        tax_credit=credits.tax_credit(db, p, None, None),
        id=uuid4(),
        key=uuid4(),
        owner=p.owner,
        payment_id=p.id,
        state="refunded",
        reviewer=reviewer,
        reason=reason,
        created=now(),
    )
    db.add(refund)
    record(db, actor, "refund.return", refund.id, p.outlet, reason)
