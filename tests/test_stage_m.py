"""Cross-feature business checks using one synthetic customer order."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_partners import activate, handover, mine, owner, reverse, sale
from test_payments import get

from app.features.delivery.models import Shipment, Step
from app.features.finance.models import FinanceEvent, Invoice, Journal
from app.features.governance.models import Audit
from app.features.inventory.models import Balance
from app.features.orders.models import Event, Order, Quote
from app.features.partners.models import Entry
from app.features.payments.models import Payment, Refund


def test_sale_through_return(flow: Flow) -> None:
    f = flow
    f.release()
    assert f.free() == 9
    order = sale(f, activate(f, "agent", rate=5))
    oid = UUID(order)
    agent = UUID(owner(f))
    assert f.free() == 8
    assert Decimal(mine(f)["pending"]) == 80
    handover(f, order)
    assert Decimal(mine(f)["available"]) == 80
    assert Decimal(mine(f, 0)["points"]) == 16
    with Session(f.engine) as db:
        paid = db.scalars(select(Payment).filter_by(order_id=oid)).one()
        assert paid.state == "paid"
        invoice_id = db.scalars(select(Invoice.id).filter_by(payment_id=paid.id)).one()
    reverse(f, order)
    assert f.free() == 9
    assert get(f, "orders/" + order)["state"] == "refunded"
    get(f, "orders/" + order, 2, 404)
    assert Decimal(mine(f)["available"]) == Decimal(mine(f, 0)["points"]) == 0
    with Session(f.engine) as db:
        row = db.get_one(Order, oid)
        quote = db.get_one(Quote, row.quote_id)
        payment = db.scalars(select(Payment).filter_by(order_id=oid)).one()
        refund = db.scalars(select(Refund).filter_by(payment_id=payment.id)).one()
        invoice = db.scalars(select(Invoice).filter_by(order_id=oid)).one()
        shipment = db.get_one(Shipment, oid)
        assert (
            row.state == payment.state == refund.state == shipment.stage == "refunded"
        )
        assert shipment.restock and shipment.inspector and shipment.reviewer
        assert shipment.inspector != shipment.reviewer
        assert invoice.id == invoice_id and invoice.payment_id == payment.id
        assert quote.total == payment.amount == refund.amount == 1600
        assert quote.outlet == shipment.outlet == payment.outlet == f.src
        assert quote.owner == row.owner == payment.owner == refund.owner
        assert sorted(db.scalars(select(Event.state).filter_by(order_id=oid))) == [
            "paid",
            "pending",
            "refunded",
        ]
        assert sorted(db.scalars(select(Step.version).filter_by(order_id=oid))) == list(
            range(1, 10)
        )
        balance = db.scalars(select(Balance).filter_by(outlet=f.src)).one()
        assert (balance.units, balance.reserved) == (9, 0)
        assert (
            db.scalars(
                select(Audit).filter_by(
                    outlet=f.src, action="refund.return", target=refund.id
                )
            )
            .one()
            .actor
            != row.owner
        )
        capture, reversal = db.scalars(
            select(Journal).filter_by(payment_id=payment.id).order_by(Journal.kind)
        ).all()
        assert capture.outlet == reversal.outlet == f.src
        assert reversal.reversal_of == capture.id
        assert capture.amount == reversal.amount == quote.total
        assert (capture.debit, capture.credit) == (reversal.credit, reversal.debit)
        returned, earned = db.scalars(
            select(FinanceEvent)
            .where(
                FinanceEvent.target == oid, FinanceEvent.action.in_(["sale", "return"])
            )
            .order_by(FinanceEvent.action)
        ).all()
        assert earned.outlet == returned.outlet == f.src
        assert returned.details["reversal_of"] == str(earned.id)
        assert (
            Decimal(returned.details["amount"])
            == Decimal(earned.details["amount"])
            == quote.total
        )
        assert (
            returned.details["debit"] == earned.details["credit"]
            and returned.details["credit"] == earned.details["debit"]
        )
        credits = db.scalars(select(Entry).filter_by(source=oid)).all()
        assert len(credits) == 4
        ledger = {entry.kind: entry for entry in credits}
        for kind, amount in [("loyalty", 16), ("commission", 80)]:
            original, correction = ledger[kind], ledger[kind + "_reversal"]
            assert original.owner == (agent if kind == "commission" else row.owner)
            assert (
                original.owner == correction.owner
                and original.outlet == correction.outlet == f.src
            )
            assert original.amount == -correction.amount == amount
            assert correction.reversal_of == original.id
