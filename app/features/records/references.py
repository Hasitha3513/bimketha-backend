"""Outlet-scoped, allow-listed worksheet values from the owning services."""

import json
from decimal import Decimal
from hashlib import sha256
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.models import Pack, Product
from app.features.delivery.models import Shipment
from app.features.engagement.models import Entry
from app.features.finance.models import FinanceEvent, TillEntry
from app.features.governance.models import Grant
from app.features.inventory.commands import check, now, today
from app.features.inventory.models import Allocation, Balance, Movement
from app.features.orders.models import Order, Quote
from app.features.packaging.models import Batch
from app.features.partners import network, trade
from app.features.partners.models import Agreement, Attribution, Proposal
from app.features.payments.models import Payment
from app.features.pos.models import Receipt, Shift
from app.features.warehouse.models import Purchase

from .models import WorkItem
from .policy import DIRECTORY
from .routing import OWNERS, PROPOSALS, REFERENCES
from .schemas import Source
from .sources import value

Fields = dict[str, Any]


def partner(row: Agreement | Proposal, c: str) -> tuple[str, Fields]:
    if isinstance(row, Agreement):
        kind = (
            "trade"
            if c.startswith("10")
            else "franchise"
            if c.startswith("06") or c == "12-031"
            else "agent"
        )
        check(
            row.kind == kind and row.active and row.starts <= today() <= row.ends, 422
        )
        t = row.terms
        return kind, {
            "Member": row.owner,
            "Agent": row.owner,
            "Credential expiry": row.ends,
            "Agreement version": row.version,
            "Renewal date": row.ends,
            "Version": row.version,
            "Expiry": row.ends,
            "Agreement": row.id,
            "Effective date": row.starts,
            "Expiry date": row.ends,
            "Store name": t.get("name"),
            "Responsible team": row.owner,
            "Outlet": row.outlet,
            "Manager": row.owner,
            "Reference": row.id,
            "Credit facility": t.get("credit"),
            "Assigned region": t.get("territory", row.outlet),
            "Territory code": t.get("territory", row.outlet),
        }
    check(row.kind == PROPOSALS[c] and row.state != "rejected", 422)
    data = row.snapshot
    if row.kind in ("apply", "statement"):
        kind = (
            "agent"
            if c.startswith("05") or c == "12-019"
            else "trade"
            if c.startswith("10")
            else "franchise"
        )
        check(data.get("kind") == kind, 422)
    return f"{row.kind} · {row.state}", {
        "Reference": row.id,
        "Amount": row.amount,
        "Approved payout": row.amount if row.state == "posted" else None,
        "Date": row.created.date(),
        "Lead": row.parent or row.id,
        "Pipeline value": data.get("value"),
        "Units": data.get("units"),
        "Ordered units": data.get("units"),
        "Minimum order": data.get("terms", {}).get("minimum"),
        "Product": data.get("sku") or data.get("terms", {}).get("sku"),
        "Quantity": data.get("units"),
        "Order": row.id,
        "Distributor": row.owner,
        "Total": row.amount,
        "Case": row.id,
        "Partner": row.owner,
        "Gross remittance": row.amount,
        "Payout requested": row.amount,
        "Business name": data.get("name"),
        "Outlet name": data.get("name"),
        "Location": data.get("territory"),
        "Documents": data.get("evidence"),
        "Status": row.state,
        "Task": row.id,
        "Due date": row.due,
        "Requested change": row.kind,
    }


def commerce(
    db: Session, row: Order | Shipment | Payment, c: str
) -> tuple[str, Fields]:
    if isinstance(row, Payment):
        check(row.state in ("paid", "refunded"), 422)
        return row.state, {
            "Reference": row.id,
            "Amount": row.amount,
            "Date": row.created.date(),
            "Merchant payment ID": row.id,
        }
    order = db.get_one(Order, row.order_id) if isinstance(row, Shipment) else row
    quote = db.get_one(Quote, order.quote_id)
    fields: Fields = {
        "Order": order.id,
        "Receipt": order.id,
        "Customer": order.owner,
        "Total": quote.total,
        "Payment": order.state,
        "Requested lines": len(quote.lines),
        "Amount": quote.total,
        "Reference": order.id,
        "Event": order.id,
        "Status": order.state,
        "Stock location": quote.outlet,
    }
    if isinstance(row, Order):
        if c == "12-023":
            attr = db.get(Attribution, order.id)
            check(attr and attr.kind == "commission", 422)
            assert attr
            fields.update({"Tracked agent": attr.partner, "Rule version": attr.version})
        return order.state, fields
    check(row.outlet == quote.outlet, 422)
    if c in ("06-027", "07-028"):
        check(row.desk and row.stage == "delivered", 422)
        fields["Pickup"] = row.desk
    if c == "11-008":
        check(row.stage == "failed", 422)
    if c == "11-009":
        check(row.collector, 422)
        fields["Expected COD"] = quote.total
    if c == "11-010":
        check(row.stage in ("held", "inspected", "approved", "refunded"), 422)
    if c == "09-013":
        check(row.stage in ("picked", "packed", "dispatched", "delivered"), 422)
    if c == "11-006":
        check(row.tracking, 422)
    fields.update(
        {
            "Status": row.stage,
            "Manifest quantity": sum(int(x["units"]) for x in quote.lines),
            "Dispatched units": sum(int(x["units"]) for x in quote.lines),
            "Responsible team": row.driver or row.outlet,
            "Details": row.tracking or row.stage,
            "Driver": row.driver,
        }
    )
    return row.stage, fields


def stock(
    db: Session, row: Batch | Purchase | Movement | Product, c: str
) -> tuple[str, Fields]:
    if isinstance(row, Product):
        check(row.published, 422)
        pack = db.scalar(
            select(Pack).filter_by(revision=row.published).order_by(Pack.position)
        )
        check(pack, 422)
        assert pack
        return row.slug, {
            "Product": row.slug,
            "SKU": pack.sku,
            "Variant SKU": pack.sku,
            "Parent SKU": row.slug,
            "Location": row.outlet,
            "List price": pack.price,
            "Price": pack.price,
            "Grams per pack": pack.size * (1000 if pack.unit == "kg" else 1)
            if pack.unit in ("g", "kg")
            else None,
        }
    if isinstance(row, Purchase):
        if c != "06-016":
            check(row.code, 422)
        return row.reference, {
            "PO": row.reference,
            "Supplier": row.supplier,
            "Total": row.cost,
            "Batch": row.code,
            "Ordered quantity": row.grams,
            "Receipt quantity": row.grams,
            "Weight": row.grams,
            "Expiry date": row.expiry,
            "Location": row.outlet,
            "SKU": row.slug,
            "Bulk grams": row.grams - row.returned_g,
            "Reserved grams": row.grams - row.returned_g - row.remaining,
            "Status": row.state,
        }
    if isinstance(row, Movement):
        batch = db.get_one(Batch, row.batch)
        current: int | None = None
        if c == "09-015":
            balance = db.get(Balance, (row.outlet, row.batch))
            check(balance and balance.units > 0, 422)
            assert balance
            current = balance.units
        fields: Fields = {
            "Batch": batch.code,
            "SKU": batch.sku,
            "Current quantity": current,
            "Batch units": row.balance - row.delta,
            "Delivered units": row.balance - row.delta,
        }
        if c == "06-021":
            line = db.get(Allocation, row.reference)
            check(
                row.action == "dispatch"
                and line
                and line.outlet == row.outlet
                and line.kind == "transfer"
                and line.state == "received",
                422,
            )
            assert line
            fields.update(
                {
                    "Source": row.outlet,
                    "Destination": line.destination,
                    "Quantity": line.units,
                    "Free units": row.balance - row.delta - row.reserved,
                }
            )
        if c == "06-022":
            check(row.action == "damage", 422)
            fields["Quantity"] = -row.delta
        if c == "06-020":
            check(row.delta < 0, 422)
            fields["Quantity"] = -row.delta
        return row.action, fields
    source = db.get_one(Purchase, row.source)
    line_balance = db.get(Balance, (row.outlet, row.id))
    if c == "08-024":
        check(row.held or row.recalled, 422)
    if c == "08-026":
        check(row.recalled, 422)
    if c in ("08-017", "09-010"):
        check(row.state == "released" and line_balance, 422)
    if c in ("08-011", "08-015"):
        check(row.state == "reserved", 422)
    if c == "08-023":
        check(
            not row.held and not row.recalled and row.state in ("review", "released"),
            422,
        )
    return row.code, {
        "Batch": row.code,
        "Lot": row.code,
        "Order": row.id,
        "Supplier batch": source.code,
        "Supplier": source.supplier,
        "Product": source.slug,
        "SKU": row.sku,
        "Location": row.outlet,
        "Status": row.state,
        "Source batch": source.code,
        "Parent batch": source.code,
        "Child batch": row.code,
        "Expiry": row.expiry,
        "Expiry date": row.expiry,
        "Source expiry": source.expiry,
        "Finished expiry": row.expiry,
        "Use by": row.expiry,
        "Weight": row.used_g,
        "Received kg": Decimal(source.grams) / 1000,
        "Pack size": row.size_g,
        "Planned units": row.units,
        "Planned packs": row.units,
        "Planned output": row.units,
        "Waste": row.waste,
        "Input grams": row.used_g,
        "Good grams": row.units * row.size_g,
        "Reject grams": row.rejects * row.size_g,
        "Waste grams": row.waste,
        "Returned grams": 0,
        "Packed units": row.units + row.rejects,
        "Rejected units": row.rejects,
        "Input kg": Decimal(row.used_g) / 1000,
        "Lost kg": Decimal(row.rejects * row.size_g + row.waste) / 1000,
        "Actual kg": Decimal(row.units * row.size_g) / 1000,
        "Affected quantity": row.units,
        "Traceable units": row.units,
        "Released units": line_balance.units if line_balance else None,
        "Reserved units": line_balance.reserved if line_balance else None,
    }


def desk(db: Session, row: Any, c: str) -> tuple[str, Fields]:
    if isinstance(row, Shift):
        entries = (
            list(db.scalars(select(TillEntry).filter_by(shift=row.id)))
            if c == "07-023"
            else []
        )
        return row.device, {
            "Gross takings": sum(e.amount for e in entries if e.kind == "sale"),
            "Returns": sum(e.amount for e in entries if e.kind == "refund"),
            "Outlet": row.outlet,
            "Terminal": row.device,
            "Operator": row.cashier,
            "Reference": row.id,
            "Date": row.day,
        }
    if isinstance(row, Receipt):
        refunded = sum(
            db.scalars(
                select(TillEntry.amount).filter_by(receipt=row.id, kind="refund")
            ),
            Decimal(),
        )
        if c == "07-019":
            check(not refunded, 422)
        if c == "12-038":
            check(refunded, 422)
        if c == "07-009":
            check(row.agent, 422)
        if c == "07-012":
            check(row.cash > 0, 422)
        if c == "07-013":
            check(row.electronic > 0, 422)
        if c == "07-014":
            check(row.cash > 0 and row.electronic > 0, 422)
        if c == "07-025":
            check(row.offline, 422)
        return row.device, {
            "Receipt": row.id,
            "Reference": row.id,
            "Agent code": row.agent,
            "Order reference": row.id,
            "Transaction": row.client_id,
            "Terminal": row.device,
            "Date": row.at.date(),
            "Issued date": row.at.date(),
            "Cashier": row.cashier,
            "Total": row.total,
            "Amount": row.cash
            if c == "07-012"
            else row.electronic
            if c == "07-013"
            else row.total,
            "Cash tendered": row.cash + row.change,
            "Bill total": row.total,
            "Cash portion": row.cash,
            "Original POS sale": row.total,
            "Requested return": refunded,
            "Refunded to date": refunded,
            "Net purchases": row.total,
            "Receipt tax": 0,
            "Card portion": row.electronic
            if row.method == "card"
            else 0
            if row.method == "qr"
            else None,
            "QR portion": row.electronic
            if row.method == "qr"
            else 0
            if row.method == "card"
            else None,
            "Returnable quantity": sum(x["units"] for x in row.lines),
        }
    if isinstance(row, Grant):
        check(not row.revoked and row.expires > now(), 422)
        return row.role, {
            "User": row.account,
            "Role": row.role,
            "Scope": row.outlet,
            "Status": "Active",
        }
    if isinstance(row, FinanceEvent):
        check(row.action == ("match" if c == "13-007" else "post"), 422)
        return row.action, {
            "Reference": row.id,
            "Date": row.at.date(),
            "Amount": row.details.get("amount"),
            "Statement amount": row.details.get("amount"),
        }
    if isinstance(row, Entry):
        check(
            row.kind == {"14-013": "course", "15-003": "guide"}.get(c, "page")
            and row.state not in ("archived", "rejected"),
            422,
        )
        return row.kind, {
            "Title": row.details.get("title"),
            "Course": row.id,
            "Question": row.details.get("title"),
            "Category": row.kind,
        }
    assert isinstance(row, WorkItem)
    check(
        row.kind
        in {
            "06-010": {"shift", "leave"},
            "06-044": {"document"},
            "12-047": {"employee", "payroll"},
            "12-048": {"document"},
        }[c],
        422,
    )
    return row.kind, {
        "Employee": row.parent or row.id,
        "Date": row.details.get("day"),
        "Status": row.state,
        "Document": row.reference,
        "Type": row.details.get("category"),
        "Version": row.version,
        "Owner": row.parent,
        "Amount": row.amount + Decimal(row.details.get("deductions", "0"))
        if row.kind == "payroll"
        else None,
        "Pay period": row.details.get("month"),
        "Payroll deductions": row.details.get("deductions"),
    }


def snapshot(db: Session, code: str, row: Any) -> Source:
    c = code[3:]
    name = REFERENCES[c]
    if isinstance(row, (Agreement, Proposal)):
        label, values = partner(row, c)
        if isinstance(row, Agreement) and c == "10-006":
            credit = trade.credit(db, row)
            values["Credit facility"] = credit.limit - credit.committed
            values["Outstanding invoices"] = credit.outstanding
            label += f" · {credit.committed} committed"
        if isinstance(row, Agreement) and c in ("05-005", "05-006", "12-022"):
            profile = network.profile(db, row)
            visible = (
                profile.snapshot["visible"]
                if profile
                else not row.terms.get("application")
            )
            values["Store status"] = "Approved" if visible else "Unpublished"
            if profile:
                values["Store name"] = profile.snapshot["name"]
            label += " · " + values["Store status"]
    elif isinstance(row, (Order, Shipment, Payment)):
        label, values = commerce(db, row, c)
    elif isinstance(row, (Batch, Purchase, Movement, Product)):
        label, values = stock(db, row, c)
    else:
        label, values = desk(db, row, c)
    identity = row.order_id if isinstance(row, Shipment) else row.id
    names = {f["label"] for f in DIRECTORY[code]["fields"]}
    fields = {k: value(v) for k, v in values.items() if k in names and v is not None}
    check(
        fields
        and all(
            len(v) <= 180 and v == v.strip() and v.isprintable()
            for v in fields.values()
        ),
        422,
    )
    state = {column.key: getattr(row, column.key) for column in row.__table__.columns}
    version = sha256(
        json.dumps([code, state, fields], sort_keys=True, default=str).encode()
    ).hexdigest()
    return Source(
        id=str(identity),
        label=f"{name} · {label} · {identity}",
        fields=fields,
        version=version,
    )


def scoped(outlet: str, code: str) -> Any:
    model: Any = OWNERS[REFERENCES[code[3:]]][0]
    if model is Order:
        return (
            select(Order)
            .join(Quote, Order.quote_id == Quote.id)
            .where(Quote.outlet == outlet)
        )
    return select(model).filter_by(outlet=outlet)


def resolve(db: Session, outlet: str, code: str, id: UUID) -> Source:
    model: Any = OWNERS[REFERENCES[code[3:]]][0]
    pk = Shipment.order_id if model is Shipment else model.id
    row = db.scalar(
        scoped(outlet, code)
        .where(pk == id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if row is None:
        raise HTTPException(404)
    return snapshot(db, code, row)


def choices(db: Session, outlet: str, code: str) -> list[Source]:
    results = []
    for row in db.scalars(scoped(outlet, code)):
        try:
            results.append(snapshot(db, code, row))
        except HTTPException as error:
            if error.status_code != 422:
                raise
    return sorted(results, key=lambda source: source.label)
