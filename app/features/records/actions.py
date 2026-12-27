import re
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.features.catalog import repository as catalog
from app.features.catalog.domain import priced
from app.features.catalog.service import published_pack
from app.features.inventory.commands import check, now, today
from app.features.packaging import service as packaging
from app.features.packaging.schemas import PackRun
from app.features.pos import service as pos
from app.features.pos.schemas import Drawer, OpenShift
from app.features.warehouse import schemas as wh
from app.features.warehouse import service as warehouse
from app.features.warehouse.models import Purchase, Supplier

from . import repository as repo
from .models import WorkspaceRecord
from .operations import CHART, create


def number(raw: str) -> int:
    check(re.fullmatch(r"\d{1,9}(?:\.0{1,2})?", raw), 422)
    return int(Decimal(raw))


def apply(db: Session, actor: UUID, row: WorkspaceRecord, reason: str) -> UUID:
    code = row.code[3:]
    v, d, outlet = row.fields, row.options, row.outlet
    source = UUID(row.source["id"]) if row.source else None
    key = uuid4()
    if code == "07-003":
        return pos.command(
            db,
            actor,
            outlet,
            OpenShift(
                key=key,
                reason=reason,
                action="open",
                device=v["Terminal"],
                opening=Decimal(v["Opening cash"]),
            ),
        ).id
    if code in ("07-021", "07-022"):
        assert source and row.source
        return pos.command(
            db,
            actor,
            outlet,
            Drawer(
                key=key,
                reason=reason,
                action="close"
                if code == "07-022"
                else "cash_in"
                if v["Type"] == "Cash in"
                else "cash_out",
                shift=source,
                version=int(row.source["version"]),
                amount=Decimal(v.get("Amount") or v["Counted cash"]),
            ),
        ).id
    if code == "08-013":
        assert source
        purchase = db.get(Purchase, source)
        assert purchase
        _, size = published_pack(db, outlet, purchase.slug, d["sku"])
        check(size == Decimal(v["Grams per pack"]))
        return packaging.command(
            db,
            actor,
            outlet,
            PackRun(
                action="pack",
                order=source,
                key=key,
                reason=reason,
                code=d["batch"],
                sku=d["sku"],
                units=number(v["Planned packs"]),
                waste=number(d["waste"]),
                rejects=number(d["rejects"]),
            ),
        ).id
    if code == "09-002":
        return warehouse.command(
            db,
            actor,
            outlet,
            wh.Vendor(
                action="supplier",
                key=key,
                reason=reason,
                name=v["Supplier"],
                contact=d["contact"],
            ),
        ).id
    if code in ("09-006", "05-031", "10-005"):
        published = catalog.public(
            db, outlet, now(), 1, slug=d["slug"], for_checkout=True
        )
        check(
            published
            and published[0][1].name["en"].casefold() == v["Product"].casefold()
        )
        revision = published[0][1]
        qty = number(v["Quantity"])
        if code == "09-006":
            vendor = db.get(Supplier, UUID(d["supplier"]))
            check(
                vendor
                and vendor.outlet == outlet
                and vendor.normalized == v["Supplier"].casefold()
            )
            return warehouse.command(
                db,
                actor,
                outlet,
                wh.Order(
                    action="order",
                    key=key,
                    reason=reason,
                    reference=d["reference"],
                    slug=d["slug"],
                    supplier=UUID(d["supplier"]),
                    grams=qty * number(d["grams"]),
                    cost=qty * Decimal(v["Unit cost"]),
                ),
            ).id
        check(
            d["consent"] == "Confirmed"
            and date.fromisoformat(d["valid"]) >= today()
            and number(d["discount"]) <= 100,
            422,
        )
        prices = [
            priced(pack, "en", now()).price
            for pack in catalog.packs(db, [revision.id])[revision.id]
            if pack.sku == d["sku"]
        ]
        check(prices)
        total = (prices[0] * qty * (100 - number(d["discount"])) / 100).quantize(
            Decimal(1), rounding=ROUND_HALF_UP
        ) + number(d["freight"])
        check(
            total > 0
            and total
            == (
                Decimal(v["Quote amount"])
                if code == "05-031"
                else Decimal(v["Quoted rate"]) * qty
            )
        )
        return create(
            db,
            outlet,
            actor,
            "quote",
            str(row.id),
            v | d,
            total,
            "draft",
            origin=row.id,
        ).id
    if code == "09-007":
        assert source
        return warehouse.command(
            db,
            actor,
            outlet,
            wh.Receive(
                key=key,
                reason=reason,
                action="receive",
                order=source,
                code=v["Supplier batch"],
                bin=d["bin"],
                expiry=date.fromisoformat(v["Expiry"]),
            ),
        ).id
    if code == "09-008":
        assert source
        return warehouse.command(
            db,
            actor,
            outlet,
            wh.Inspect(
                key=key,
                reason=reason,
                action="approve_receipt"
                if number(v["Sampled units"]) == number(v["Accepted units"])
                else "reject_receipt",
                order=source,
            ),
        ).id
    if code == "06-009":
        check(v["Outlet"] == outlet and number(d["rate"]) > 0, 422)
        return create(
            db,
            outlet,
            actor,
            "employee",
            v["Employee"].casefold(),
            v | d,
            Decimal(d["rate"]),
            origin=row.id,
        ).id
    if code == "15-002":
        assert source
        ticket = repo.item(db, outlet, source)
        check(
            ticket.maker != actor
            and ticket.maker != row.maker
            and ticket.maker != row.reviewer,
            403,
        )
        ticket.details = {
            **ticket.details,
            "response": v["Response"],
            "response_record": str(row.id),
        }
        ticket.state = "resolved"
        ticket.version += 1
        return ticket.id
    if code in ("14-012", "14-014"):
        return create(
            db,
            outlet,
            actor,
            "lesson" if code == "14-012" else "quiz",
            str(row.id),
            v | d,
            state="draft",
            origin=row.id,
        ).id
    if code in ("13-010", "13-012") or (code == "13-004" and d):
        check(re.fullmatch(r"[1-9]\d{3}-(0[1-9]|1[0-2])", d["month"]), 422)
        if code == "13-012":
            return create(
                db,
                outlet,
                actor,
                "budget",
                d["month"] + "/" + d["centre"].casefold(),
                d,
                Decimal(v["Budget"]),
                "active",
                origin=row.id,
            ).id
    amount = Decimal(v["Amount"])
    if code == "13-004":
        debit, credit = v["Debit account"], v["Credit account"]
        check(
            debit != credit
            and {debit, credit} <= CHART
            and amount == Decimal(v["Debit amount"]) == Decimal(v["Credit amount"]),
            422,
        )
        return create(
            db,
            outlet,
            actor,
            "journal",
            v["Reference"],
            {**d, "debit": debit, "credit": credit},
            amount,
            origin=row.id,
        ).id
    if code == "13-010":
        check(amount == Decimal(v["Cost"]), 422)
        return create(
            db,
            outlet,
            actor,
            "asset",
            v["Reference"],
            v | d | {"debit": "Equipment", "credit": "Bank"},
            amount,
            origin=row.id,
        ).id
    assert source and code in ("13-005", "13-006", "13-008")
    doc = repo.item(db, outlet, source)
    check(
        amount
        == Decimal(
            v.get("Receipts applied") or v.get("Payments applied") or v["Allocation"]
        )
        and 0 < amount <= doc.remaining
    )
    doc.remaining -= amount
    doc.version += 1
    debit, credit = (
        ("Cash", "Receivables")
        if doc.kind == "invoice"
        else ("Supplier payable", "Cash")
    )
    return create(
        db,
        outlet,
        actor,
        "allocation",
        str(row.id),
        {"debit": debit, "credit": credit},
        amount,
        parent=source,
        origin=row.id,
    ).id
