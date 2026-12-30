"""Shared order activity and outlet triage. Review notes never mutate fulfillment."""

from typing import Literal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.delivery.models import Shipment, Step
from app.features.governance.audit import record
from app.features.governance.models import Audit
from app.features.governance.service import require
from app.features.inventory.commands import REVIEWERS, check, now
from app.features.payments.models import Payment, Refund

from . import repository
from .models import Event, Order, OrderReview, Quote
from .schemas import Activity, OrderTransition, QueueItem, ReviewCommand, ReviewNote

PAYMENT_ISSUES = ("failed", "late", "rejected")
REFUND_ISSUES = ("pending", "approved")
DELIVERY_ISSUES = ("failed", "requested", "authorized", "held", "inspected", "approved")
QueueFilter = Literal["all", "pending", "paid", "closed", "exceptions"]


def project(db: Session, order: Order, q: Quote, shipment: Shipment) -> QueueItem:
    oid = order.id
    payments = list(
        db.scalars(
            select(Payment).filter_by(order_id=oid).order_by(Payment.created.desc())
        )
    )
    payment = payments[0] if payments else None
    refunds = (
        list(
            db.scalars(
                select(Refund)
                .where(Refund.payment_id.in_([p.id for p in payments]))
                .order_by(Refund.created.desc())
            )
        )
        if payments
        else []
    )
    refund = next((r for r in refunds if payment and r.payment_id == payment.id), None)
    events = db.scalars(select(Event).filter_by(order_id=oid))
    history = [
        OrderTransition(at=e.created, source="order", state=e.state) for e in events
    ]
    state = order.state
    if state == "pending" and order.expires <= now():
        state = "expired"
        history.append(OrderTransition(at=order.expires, source="order", state=state))
    targets = [p.id for p in payments] + [r.id for r in refunds]
    if targets:
        for a in db.scalars(
            select(Audit).where(Audit.outlet == q.outlet, Audit.target.in_(targets))
        ):
            if a.action.startswith(("payment.", "refund.", "sandbox.callback.")):
                history.append(
                    OrderTransition(at=a.at, source="payment", state=a.action)
                )
    for step in db.scalars(select(Step).filter_by(order_id=oid)):
        history.append(
            OrderTransition(at=step.at, source="fulfillment", state=step.stage)
        )
    history.sort(key=lambda e: e.at)
    reviews = list(
        db.scalars(
            select(OrderReview).filter_by(order_id=oid).order_by(OrderReview.version)
        )
    )
    notes = [ReviewNote.model_validate(n) for n in reviews]
    issues = []
    if payment and payment.state in PAYMENT_ISSUES:
        issues.append("payment_" + payment.state)
    if refund and refund.state in REFUND_ISSUES:
        issues.append("refund_" + refund.state)
    if shipment.stage in DELIVERY_ISSUES:
        issues.append(shipment.stage)
    if state == "expired":
        issues.append("expired")
    context = "/".join(
        [
            state,
            str(shipment.version),
            payment.state if payment else "none",
            str(payment.id if payment else ""),
            str(refund.id if refund else ""),
            refund.state if refund else "",
        ]
    )
    last = reviews[-1] if reviews else None
    review = "open" if issues else "clear"
    if last:
        if last.action == "resolve":
            if last.context == context:
                review = "resolved"
        else:
            review = (
                "acknowledged"
                if last.action == "acknowledge" and last.context == context
                else "open"
            )
            if not issues:
                issues.append("staff_flag")
    return QueueItem(
        id=oid,
        outlet=q.outlet,
        state=state,
        total=q.total,
        payment=payment.state if payment else "none",
        refund=refund.state if refund else None,
        fulfillment=shipment.stage,
        history=history,
        context=context,
        issues=issues,
        notes=notes,
        review=review,
        gift=bool(q.options and q.options["selected"]["gift"]),
        units=sum(x["units"] for x in q.lines),
    )


def activity(db: Session, actor: UUID, oid: UUID) -> Activity:
    row = repository.order(db, actor, oid)
    item = project(
        db, row, repository.quote(db, actor, row.quote_id), db.get_one(Shipment, oid)
    )
    return Activity.model_validate(item.model_dump(include=set(Activity.model_fields)))


def queue(
    db: Session,
    actor: UUID,
    outlet: str,
    kind: QueueFilter,
    oid: UUID | None,
    page: int,
) -> list[QueueItem]:
    require(db, actor, outlet, *REVIEWERS, area="orders")
    query = (
        select(Order, Quote, Shipment)
        .join(Quote, Quote.id == Order.quote_id)
        .join(Shipment, Shipment.order_id == Order.id)
        .where(Quote.outlet == outlet, Shipment.outlet == outlet)
        .order_by(Order.created.desc(), Order.id)
    )
    if oid:
        query = query.where(Order.id == oid)
    if kind == "pending":
        query = query.where(
            (Order.state == "cod")
            | ((Order.state == "pending") & (Order.expires > now()))
        )
    if kind == "paid":
        query = query.where(Order.state == "paid")
    if kind == "closed":
        query = query.where(
            (Order.state.in_(["expired", "cancelled", "refunded"]))
            | ((Order.state == "pending") & (Order.expires <= now()))
        )
    if kind == "exceptions":
        # Exclude unaffected orders before loading timelines. Recheck latest
        # payment attempts and staff resolutions in the shared projection.
        query = query.where(
            (Order.state == "expired")
            | ((Order.state == "pending") & (Order.expires <= now()))
            | Shipment.stage.in_(DELIVERY_ISSUES)
            | select(OrderReview.id).where(OrderReview.order_id == Order.id).exists()
            | select(Payment.id)
            .where(Payment.order_id == Order.id, Payment.state.in_(PAYMENT_ISSUES))
            .exists()
            | select(Refund.id)
            .join(Payment)
            .where(Payment.order_id == Order.id, Refund.state.in_(REFUND_ISSUES))
            .exists()
        ).execution_options(yield_per=50)
    else:
        query = query.offset(page * 25).limit(25)
    results = []
    skip = page * 25
    for row, q, ship in db.execute(query):
        item = project(db, row, q, ship)
        if kind == "exceptions":
            if item.review not in ("open", "acknowledged"):
                continue
            if skip:
                skip -= 1
                continue
        results.append(item)
        if len(results) == 25:
            break
    return results


def review(
    db: Session, actor: UUID, outlet: str, oid: UUID, data: ReviewCommand
) -> ReviewNote:
    require(db, actor, outlet, *REVIEWERS, area="orders")
    row = db.scalar(
        select(Order)
        .join(Quote)
        .where(Order.id == oid, Quote.outlet == outlet)
        .with_for_update(of=Order)
    )
    check(row, 404)
    assert row
    check(row.owner != actor, 403)
    prior = db.scalar(select(OrderReview).filter_by(actor=actor, key=data.key))
    if prior:
        check(
            (prior.order_id, prior.action, prior.context, prior.version, prior.reason)
            == (oid, data.action, data.context, data.version + 1, data.reason)
        )
        return ReviewNote.model_validate(prior)
    item = project(db, row, db.get_one(Quote, row.quote_id), db.get_one(Shipment, oid))
    check(item.context == data.context and len(item.notes) == data.version)
    check(
        item.review
        in {
            "flag": ("clear", "resolved"),
            "acknowledge": ("open",),
            "resolve": ("acknowledged",),
        }[data.action]
    )
    note = OrderReview(
        order_id=oid,
        actor=actor,
        key=data.key,
        context=data.context,
        version=data.version + 1,
        reason=data.reason,
        action=data.action,
        at=now(),
    )
    db.add(note)
    db.flush()
    record(db, actor, "order.review." + data.action, oid, outlet, data.reason)
    return ReviewNote.model_validate(note)
