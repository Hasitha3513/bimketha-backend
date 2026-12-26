from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.delivery.models import Shipment
from app.features.finance.models import Journal, TillEntry
from app.features.inventory.commands import today
from app.features.inventory.repository import rows, usable
from app.features.partners.models import Agreement, Proposal
from app.features.partners.trade import credit
from app.features.payments.models import Payment, Refund
from app.features.pos.models import Shift
from app.features.records.models import WorkItem

from . import repository as repo
from .schemas import Report


def metrics(db: Session, outlet: str) -> dict[str, Decimal]:
    inventory = [
        (r.units - r.reserved, b.expiry)
        for r, b in rows(db, outlet)
        if usable(b) and r.units > r.reserved
    ]
    pending = ("pending", "approved")
    payments = db.scalars(
        select(Payment.amount).where(
            Payment.outlet == outlet, Payment.state.in_(pending)
        )
    )
    returns = db.scalars(
        select(Payment.amount)
        .join(Refund, Refund.payment_id == Payment.id)
        .where(Payment.outlet == outlet, Refund.state.in_(pending))
    )
    payouts = db.scalars(
        select(Proposal.amount).where(
            Proposal.outlet == outlet,
            Proposal.kind == "withdraw",
            Proposal.state.in_(pending),
        )
    )
    shifts = db.scalars(
        select(Shift).where(Shift.outlet == outlet, Shift.closed.is_not(None))
    )
    agreements = db.scalars(select(Agreement).where(Agreement.outlet == outlet))
    days = [
        i.days_overdue
        for a in agreements
        if a.kind == "trade"
        for i in credit(db, a).aging
    ]
    return {
        "stock": Decimal(sum(q for q, _ in inventory)),
        "expiry": Decimal(min(((d - today()).days for _, d in inventory), default=0)),
        "payments": sum(payments, Decimal()),
        "returns": sum(returns, Decimal()),
        "payouts": sum(payouts, Decimal()),
        "variance": sum(
            (abs(s.counted - s.expected) for s in shifts if s.counted is not None),
            Decimal(),
        ),
        "tickets": Decimal(
            len(
                list(
                    db.scalars(
                        select(WorkItem.id).where(
                            WorkItem.outlet == outlet,
                            WorkItem.kind == "ticket",
                            WorkItem.state == "open",
                        )
                    )
                )
            )
        ),
        "failures": Decimal(
            len(
                list(
                    db.scalars(
                        select(Shipment.order_id).where(
                            Shipment.outlet == outlet, Shipment.stage == "failed"
                        )
                    )
                )
            )
        ),
        "overdue": Decimal(max(days, default=0)),
    }


def report(db: Session, outlet: str) -> Report:
    online = sum(
        (
            r.amount if r.kind == "capture" else -r.amount
            for r in db.scalars(select(Journal).where(Journal.outlet == outlet))
        ),
        Decimal(),
    )
    till = sum(
        (
            t.amount if t.kind == "sale" else -t.amount
            for t in db.scalars(
                select(TillEntry)
                .join(Shift, Shift.id == TillEntry.shift)
                .where(Shift.outlet == outlet)
            )
        ),
        Decimal(),
    )

    def count(kinds: set[str], state: str) -> int:
        return len(repo.rows(db, outlet, kinds, state=state))

    return Report(
        outlet=outlet,
        online=online,
        till=till,
        net=online + till,
        published=count(repo.PUBLIC, "published"),
        active_plans=count({"plan"}, "active"),
        pending_refills=count({"renewal"}, "due"),
        certificates=count({"certificate"}, "awarded"),
        open_tasks=count({"task"}, "open"),
        metrics=metrics(db, outlet),
    )
