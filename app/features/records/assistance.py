"""Optional evidence for review worksheets. Only the owning domain posts changes."""

from collections import Counter, defaultdict
from decimal import Decimal
from hashlib import sha256
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog import repository as catalog
from app.features.catalog.domain import priced
from app.features.delivery.models import Shipment
from app.features.finance.service import till_postings
from app.features.inventory import repository as inventory
from app.features.inventory.commands import lock, now, today
from app.features.orders.models import Order
from app.features.packaging.models import Batch
from app.features.partners.models import Agreement, Attribution, Entry
from app.features.partners.repository import enabled
from app.features.payments.models import Payment
from app.features.pos.models import Register, Shift
from app.features.warehouse.models import Purchase, Supplier

from .schemas import Source

GROUPS = {
    **dict.fromkeys(
        ["05-002", "05-008", "05-009", "05-016", "05-037", "12-020"], "Agent agreement"
    ),
    **dict.fromkeys(["06-014", "07-005", "08-031", "10-010"], "Published pack"),
    **dict.fromkeys(["06-018", "08-032", "09-017"], "Stock by SKU"),
    **dict.fromkeys(["06-019", "08-027", "08-028", "08-029"], "Released batch"),
    **dict.fromkeys(
        ["06-023", "07-002", "07-030", "07-031", "07-033", "12-036"], "Active register"
    ),
    **dict.fromkeys(["06-031", "07-032", "12-035"], "Outlet POS"),
    "11-001": "Delivery queue",
    "12-040": "Open purchase",
}


def snapshot(
    code: str, outlet: str, identity: object, label: str, version: object, **fields: Any
) -> Source:
    values = {
        k: format(v.normalize(), "f") if isinstance(v, Decimal) else str(v)
        for k, v in fields.items()
    }
    token = sha256(repr((code, outlet, identity, version, values)).encode()).hexdigest()
    return Source(id=str(identity), label=label, version=token, fields=values)


def choices(db: Session, outlet: str, code: str) -> list[Source]:
    short = code[3:]
    group = GROUPS[short]
    result = []

    def add(
        identity: object, label: str, version: object, fields: dict[str, Any]
    ) -> None:
        result.append(snapshot(code, outlet, identity, label, version, **fields))

    if group == "Published pack":
        catalog.lock(db, outlet, "@product-writes")
        at = now()
        products = catalog.public(db, outlet, at, 2**31 - 1)
        packs = catalog.packs(db, [rev.id for _, rev, _ in products])
        for product, rev, _ in products:
            for pack in packs.get(rev.id, []):
                name = rev.name["en"]
                price = priced(pack, "en", at).price
                if short == "08-031" and pack.unit not in ("g", "kg"):
                    continue
                pack_fields: dict[str, dict[str, Any]] = {
                    "06-014": {"Selling price": price},
                    "07-005": {"Outlet": outlet, "SKU barcode": pack.sku},
                    "08-031": {
                        "Product": name,
                        "Grams per pack": pack.size
                        * (1000 if pack.unit == "kg" else 1),
                    },
                    "10-010": {"Product": name, "Price": price},
                }
                add(
                    product.slug + "/" + pack.sku,
                    name + " · " + pack.sku,
                    rev.id,
                    pack_fields[short],
                )
    elif group in ("Stock by SKU", "Released batch"):
        lock(db, "outlet:" + outlet)
        groups: dict[tuple[str, str], list[tuple[int, int, Batch, int]]] = defaultdict(
            list
        )
        for balance, b in inventory.rows(db, outlet):
            if inventory.usable(b) and balance.units:
                groups[str(balance.product), b.sku].append(
                    (balance.units, balance.reserved, b, balance.version)
                )
        for (product_id, sku), lots in groups.items():
            free = sum(n - r for n, r, _, _ in lots)
            stamp = [(b.id, b.expiry, n, r, v) for n, r, b, v in lots]
            if group == "Released batch":
                for n, r, b, v in lots:
                    fields: dict[str, Any] = {"Batch": b.code}
                    if short == "06-019":
                        fields = {
                            "SKU": sku,
                            "Location": outlet,
                            "Units": n,
                            "Expiry date": b.expiry,
                        }
                    elif short != "08-029":
                        fields.update(
                            {
                                "Product": sku,
                                "Pack size": f"{b.size_g} g",
                                "Expiry date": b.expiry,
                            }
                        )
                    add(b.id, b.code + " · " + sku, (v, n, r), fields)
                continue
            if short == "09-017" and not free:
                continue
            # inventory.rows orders eligible lots by expiry, then code.
            if short == "09-017":
                fields = {
                    "SKU": sku,
                    "Location": outlet,
                    "Units": free,
                    "Earliest eligible expiry": next(
                        b.expiry for n, r, b, _ in lots if n > r
                    ),
                }
            elif short == "06-018":
                fields = {
                    "SKU": sku,
                    "Location": outlet,
                    "Units": sum(x[0] for x in lots),
                    "Reserved units": sum(x[1] for x in lots),
                }
            else:
                fields = {"Available stock": free}
            add(
                product_id + "/" + sku, sku + " · " + str(free) + " free", stamp, fields
            )
    elif group == "Agent agreement":
        lock(db, "partners:" + outlet)
        for a in db.scalars(select(Agreement).filter_by(outlet=outlet, kind="agent")):
            if not enabled(db, a):
                continue
            name = a.terms["name"]
            rate = a.terms["rate"]
            if short == "05-002":
                fields = {"Name": name, "Registered code": a.id}
            elif short == "05-008":
                fields = {"Rate": rate, "Effective date": a.starts, "Status": "Active"}
            elif short == "05-009":
                fields = {"Agent rate": rate}
            elif short == "05-016":
                amounts = list(
                    db.scalars(
                        select(Entry.amount).where(
                            Entry.outlet == outlet,
                            Entry.owner == a.owner,
                            Entry.kind.in_(("commission", "commission_reversal")),
                        )
                    )
                )
                fields = {
                    "Reference": a.id,
                    "Gross commission": sum(v for v in amounts if v > 0),
                    "Clawbacks": -sum(v for v in amounts if v < 0),
                }
            else:
                sales = list(
                    db.scalars(
                        select(Payment.amount)
                        .join(Attribution, Attribution.order_id == Payment.order_id)
                        .where(
                            Attribution.partner == a.id,
                            Payment.outlet == outlet,
                            Payment.state == "paid",
                        )
                    )
                )
                if short == "05-037" and not sales:
                    continue
                fields = {"Sales": sum(sales)}
                if short == "05-037":
                    fields["Orders"] = len(sales)
                else:
                    fields.update(
                        {"Agent": name, "Network rate": rate, "Status": "Active"}
                    )
            add(a.id, f"{name} · {a.id}", a.version, fields)
    elif group in ("Active register", "Outlet POS"):
        lock(db, "pos:" + outlet)
        registers = list(
            db.scalars(
                select(Register)
                .filter_by(outlet=outlet, active=True)
                .order_by(Register.device)
            )
        )
        if not registers or registers[0].device:
            return []
        devices = registers[1:]
        if group == "Active register":
            for reg in devices:
                fields = {"Outlet": outlet, "Terminal": reg.device}
                if short == "07-002":
                    fields = {"Outlet": outlet, "Paired terminal": reg.device}
                if short == "12-036":
                    fields.update(Version=reg.version, Status="Active")
                add(
                    reg.device,
                    reg.name + " · " + reg.device,
                    (registers[0].version, reg.version),
                    fields,
                )
        elif short == "12-035":
            if devices:
                active = list(
                    db.scalars(
                        select(Shift.id)
                        .where(
                            Shift.outlet == outlet,
                            Shift.closed.is_(None),
                            Shift.device.in_([d.device for d in devices]),
                        )
                        .order_by(Shift.id)
                    )
                )
                add(
                    outlet,
                    "Enabled terminals",
                    ([(d.device, d.version) for d in devices], active),
                    {"Terminals": len(devices), "Active shifts": len(active)},
                )
        else:
            day = today()
            shifts = list(
                db.scalars(select(Shift.id).filter_by(outlet=outlet, day=day))
            )
            postings = till_postings(db, shifts)
            receipts = {p.receipt for p in postings if p.kind == "sale"}
            if receipts:
                gross = sum(p.amount for p in postings if p.kind == "sale")
                refunds = sum(p.amount for p in postings if p.kind != "sale")
                fields = {"Transactions": len(receipts)}
                if short == "06-031":
                    fields.update(Revenue=gross, Returns=refunds)
                else:
                    fields["Daily sales"] = gross - refunds
                add(day, "POS · " + str(day), sorted(p.id for p in postings), fields)
    elif group == "Open purchase":
        lock(db, "outlet:" + outlet)
        for po, supplier in db.execute(
            select(Purchase, Supplier)
            .join(Supplier, Supplier.id == Purchase.supplier)
            .where(
                Purchase.outlet == outlet,
                Supplier.outlet == outlet,
                Purchase.state == "ordered",
                ~Purchase.recalled,
            )
        ):
            add(
                po.id,
                po.reference,
                po.state,
                {
                    "PO": po.reference,
                    "Supplier": supplier.name,
                    "Amount": po.cost,
                    "Status": po.state,
                },
            )
    elif group == "Delivery queue":
        lock(db, "delivery:" + outlet)
        rows = list(
            db.scalars(
                select(Shipment)
                .join(Order, Order.id == Shipment.order_id)
                .where(
                    Shipment.outlet == outlet,
                    Shipment.desk.is_(None),
                    Order.state.in_(("paid", "cod")),
                )
                .order_by(Shipment.order_id)
            )
        )
        stages = Counter(s.stage for s in rows)
        add(
            outlet,
            "Paid and COD deliveries",
            [(s.order_id, s.version) for s in rows],
            {
                "Pending dispatch": sum(
                    stages[k] for k in ("queued", "picked", "packed")
                ),
                "In transit": stages["dispatched"],
                "Delivered": stages["delivered"],
                "Failed delivery": stages["failed"],
            },
        )
    return sorted(result, key=lambda item: item.id)
