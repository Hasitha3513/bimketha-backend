from collections import defaultdict
from collections.abc import Mapping
from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog import repository as catalog
from app.features.catalog.domain import priced
from app.features.delivery.models import Shipment
from app.features.inventory import repository as inventory
from app.features.inventory.commands import check, lock, now, today
from app.features.partners import repository as partners
from app.features.partners import rewards
from app.features.partners.models import Agreement, Attribution, Entry
from app.features.payments.models import Payment
from app.features.pos.models import Shift
from app.features.warehouse.models import Materials, Purchase

from .operations import trial
from .policy import spec
from .repository import items
from .schemas import Source


def value(x: object) -> str:
    return format(x.normalize(), "f") if isinstance(x, Decimal) else str(x)


def sources(db: Session, outlet: str, code: str) -> list[Source]:
    metadata = spec(code)
    group = metadata["lookup"]
    check(group, 422)
    names = {i["label"] for i in metadata["fields"]}
    result: list[Source] = []

    def add(
        id: object, label: str, version: object, fields: Mapping[str, object]
    ) -> None:
        result.append(
            Source(
                id=str(id),
                label=label,
                version=str(version),
                fields={k: value(v) for k, v in fields.items() if k in names},
            )
        )

    if group == "drawer":
        lock(db, "pos:" + outlet)
        for s in db.scalars(
            select(Shift).where(Shift.outlet == outlet, Shift.closed.is_(None))
        ):
            add(
                s.id,
                s.device,
                s.version,
                {
                    "Shift": s.id,
                    "Reference": s.id,
                    "Terminal": s.device,
                    "Cashier": s.cashier,
                    "Opening cash": s.opening,
                    "Expected cash": s.expected,
                    "Drawer before": s.expected,
                    "Expected float": s.expected,
                },
            )
    elif group == "stock":
        lock(db, "outlet:" + outlet)
        free: dict[tuple[UUID, str], int] = defaultdict(int)
        for balance, b in inventory.rows(db, outlet):
            if inventory.usable(b):
                free[balance.product, b.sku] += balance.units - balance.reserved
        at = now()
        for product, rev, _ in catalog.public(db, outlet, at, 2**31 - 1):
            for pack in catalog.packs(db, [rev.id]).get(rev.id, []):
                price = priced(pack, "en", at).price
                qty = free[product.id, pack.sku]
                add(
                    product.slug + "/" + pack.sku,
                    rev.name["en"] + " · " + pack.sku,
                    rev.id,
                    {
                        "Product": rev.name["en"],
                        "Price": price,
                        "Current price": price,
                        "Location": outlet,
                        "Source": outlet,
                        "SKU": pack.sku,
                        **dict.fromkeys(
                            [
                                "Outlet stock",
                                "Shelf quantity",
                                "Available inventory",
                                "Free units",
                                "Free stock",
                                "Available units",
                                "Unreserved stock",
                                "System qty",
                            ],
                            qty,
                        ),
                    },
                )
    elif group == "supply":
        lock(db, "outlet:" + outlet)
        materials = db.get(Materials, outlet)
        count = materials.pouches if materials else 0
        if code == "UX-08-008":
            add("materials", "Pouches", count, {"Material on hand": count})
        else:
            state = {"UX-09-007": "ordered", "UX-09-008": "inspection"}.get(
                code, "available"
            )
            for p in db.scalars(
                select(Purchase).where(
                    Purchase.outlet == outlet,
                    Purchase.state == state,
                    ~Purchase.recalled,
                )
            ):
                if state == "available" and (
                    not p.expiry or p.expiry < today() or not p.remaining
                ):
                    continue
                published = catalog.public(db, outlet, now(), 1, slug=p.slug)
                name = published[0][1].name["en"] if published else p.slug
                add(
                    p.id,
                    p.code or p.reference,
                    f"{p.state}/{p.remaining}",
                    {
                        "Product": name,
                        "Purchase order": p.reference,
                        "Batch": p.code,
                        "Source batch": p.code,
                        "Ordered kg": Decimal(p.grams) / 1000,
                        "Available grams": p.remaining,
                        "Unreserved grams": p.remaining,
                        "Free pouches": count,
                    },
                )
    elif group == "member":
        lock(db, "partners:" + outlet)
        if code == "UX-07-008":
            for member in db.scalars(
                select(Entry.owner).where(Entry.outlet == outlet).distinct()
            ):
                points = rewards.balance(db, outlet, member, "redeem")
                add(
                    member,
                    str(member),
                    points,
                    {"Member": member, "Available points": points},
                )
        else:
            for a in db.scalars(
                select(Agreement).where(
                    Agreement.outlet == outlet, Agreement.kind == "agent"
                )
            ):
                if not partners.enabled(db, a):
                    continue
                available = rewards.balance(db, outlet, a.owner, "withdraw")
                sales = sum(
                    db.scalars(
                        select(Payment.amount)
                        .join(Attribution, Attribution.order_id == Payment.order_id)
                        .where(
                            Attribution.partner == a.id,
                            Payment.state == "paid",
                            Payment.outlet == outlet,
                        )
                    ),
                    Decimal(),
                )
                add(
                    a.owner,
                    str(a.owner),
                    a.version,
                    {
                        "Attributed sales": sales,
                        "Available commission": available,
                        "Pending commission": rewards.pending(db, outlet, a.owner),
                        "Withdrawable balance": available,
                        "Reference": a.owner,
                        "Cleared commission": available,
                    },
                )
    elif group == "payment":
        for pay in db.scalars(
            select(Payment)
            .where(
                Payment.outlet == outlet,
                Payment.state == ("pending" if code == "UX-12-011" else "paid"),
            )
            .with_for_update()
        ):
            ship = db.get(Shipment, pay.order_id)
            if code == "UX-11-007" and (not ship or ship.stage != "dispatched"):
                continue
            if code == "UX-05-010" and not db.get(Attribution, pay.order_id):
                continue
            add(
                pay.order_id,
                str(pay.order_id),
                f"{pay.id}/{ship.version if ship else 0}",
                {
                    "Order": pay.order_id,
                    "Customer": pay.owner,
                    "Reference": pay.order_id,
                    "Eligible value": pay.amount,
                    "Refunded portion": 0,
                    "Captured amount": pay.amount,
                    "Already refunded": 0,
                    "Payment due": pay.amount,
                },
            )
    elif group == "books":
        add("books", "Posted balances", "LKR", trial(db, outlet))
    else:
        kinds = {
            "UX-13-005": {"invoice"},
            "UX-13-006": {"bill"},
            "UX-13-008": {"invoice", "bill"},
        }.get(code, set())
        for row in items(db, outlet):
            if row.kind in kinds and row.state == "posted" and row.remaining > 0:
                add(
                    row.id,
                    row.reference,
                    row.version,
                    {
                        "Reference": row.reference,
                        "Invoice total": row.remaining,
                        "Supplier bill": row.remaining,
                        "Unallocated payment": row.remaining,
                    },
                )
            if group == "ticket" and row.kind == "ticket" and row.state == "open":
                add(
                    row.id,
                    row.details["subject"],
                    row.version,
                    {"Subject": row.details["subject"]},
                )
    return sorted(result, key=lambda x: x.id)
