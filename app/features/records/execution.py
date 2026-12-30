"""Explicit execution of an approved, version-bound Stage D proposal."""

from datetime import date, time
from decimal import ROUND_HALF_UP, Decimal
from html import escape
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.delivery import service as dispatch
from app.features.delivery.schemas import Fulfill
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, lock, today
from app.features.operations import service as controls
from app.features.packaging import service as packaging
from app.features.packaging.models import Batch, Slot
from app.features.packaging.schemas import ScheduleBatch
from app.features.partners.models import Agreement
from app.features.partners.repository import enabled
from app.features.promotions.models import Campaign
from app.features.promotions.service import Stop
from app.features.warehouse import desk
from app.features.warehouse import repository as stores
from app.features.warehouse import service as supply
from app.features.warehouse.models import StorageBin
from app.features.warehouse.schemas import Labour, Order, Relocate

from . import operations, safeguards
from . import repository as repo
from .models import WorkItem, WorkspaceRecord
from .schemas import WorkDecision

Result = tuple[UUID, str]


def issue(
    db: Session,
    r: WorkspaceRecord,
    kind: str,
    ref: str,
    state: str,
    details: dict[str, str],
    amount: Decimal = Decimal(),
    parent: UUID | None = None,
) -> Result:
    item = operations.create(
        db,
        r.outlet,
        r.maker,
        kind,
        ref,
        details,
        amount,
        state,
        parent,
        r.id,
        reviewer=r.reviewer,
    )
    return item.id, kind + " · " + state


def schedule(db: Session, r: WorkspaceRecord) -> Result:
    f = r.fields
    kind = "visit"
    resource = f["Owner"].strip().casefold()
    start, end = f["Visit start"], f["Visit end"]
    check(
        resource
        and date.fromisoformat(f["Date"]) >= today()
        and time.fromisoformat(start) < time.fromisoformat(end),
        422,
    )
    for entry in db.scalars(
        select(WorkItem).filter_by(outlet=r.outlet, kind=kind, state="booked")
    ):
        d = entry.details
        if d["resource"] == resource and d["Date"] == f["Date"]:
            check(
                time.fromisoformat(start) >= time.fromisoformat(d["end"])
                or time.fromisoformat(end) <= time.fromisoformat(d["start"])
            )
    return issue(
        db,
        r,
        kind,
        str(r.id),
        "booked",
        f | {"resource": resource, "start": start, "end": end},
    )


def artwork(db: Session, r: WorkspaceRecord) -> Result:
    f = r.fields
    identity = ["Asset title", "Campaign", "Usage rights"]
    if r.code == "UX-05-026":
        check(date.fromisoformat(f["Rights expiry"]) >= today())
        return issue(db, r, "clearance", str(r.id), "cleared", f)
    produce = r.code == "UX-05-028"
    source = repo.item(
        db, r.outlet, UUID(r.options["Clearance ID" if produce else "Poster ID"])
    )
    check(
        (source.kind, source.state)
        == (("clearance", "cleared") if produce else ("poster", "ready"))
    )
    check(all(f[k] == source.details[k] for k in identity))
    expiry = source.details["Rights expiry"]
    check(date.fromisoformat(expiry) >= today())
    if produce:
        title, campaign = escape(f["Asset title"]), escape(f["Campaign"])
        svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 1000"><rect width="800" height="1000" fill="#173f32"/><path d="M400 480Q140 400 270 180Q500 215 400 480M410 480Q425 310 620 320Q600 500 410 480" fill="#bce59c"/><g fill="white" font-family="serif" text-anchor="middle"><text x="400" y="110" font-size="40">BIMKETHA</text><text x="400" y="650" font-size="54" textLength="650" lengthAdjust="spacingAndGlyphs">{title}</text><text x="400" y="830" font-size="32" textLength="520" lengthAdjust="spacingAndGlyphs">{campaign}</text></g></svg>'
        return issue(
            db,
            r,
            "poster",
            str(source.id),
            "ready",
            f | {"Rights expiry": expiry, "svg": svg},
            parent=source.id,
        )
    source.state = "released"
    source.version += 1
    source.details = {**source.details, **f, "release": str(r.id)}
    return source.id, "Poster released to outlet"


def support(db: Session, r: WorkspaceRecord) -> Result:
    o, f = r.options, r.fields
    item = repo.item(db, r.outlet, UUID(o["Ticket ID"]))
    check(
        item.kind == "ticket"
        and item.state == "open"
        and item.version == int(o["Ticket version"])
    )
    check(item.maker not in (r.maker, r.reviewer), 403)
    if r.code == "UX-15-001":
        staff = UUID(o["Assignee ID"])
        active_account(db, staff)
        require(db, staff, r.outlet, *REVIEWERS, area="records")
        check(staff != item.maker and f["Ticket"] == str(item.id))
        item.details = {
            **item.details,
            "assignee": str(staff),
            "priority": f["Priority"],
        }
        result = "Ticket assigned"
    else:
        check(
            item.details["subject"] == f["Subject"]
            and item.details["message"] == f["Message"]
        )
        check(item.details.get("assignee", str(r.maker)) == str(r.maker), 403)
        item.details = {
            **item.details,
            "response": o["Reply"],
            "response_record": str(r.id),
        }
        item.state = "resolved"
        result = "Reply delivered to ticket inbox"
    item.version += 1
    return item.id, result


def finance(db: Session, r: WorkspaceRecord) -> Result:
    f, o = r.fields, r.options
    if r.code == "UX-06-034":
        doc = repo.item(db, r.outlet, UUID(o["Invoice ID"]))
        check(
            doc.kind == "invoice"
            and doc.state == "posted"
            and doc.version == int(o["Invoice version"])
            and doc.reference == f["Reference"]
        )
        amount = Decimal(f["Payment received"])
        check(
            doc.remaining == Decimal(f["Invoice total"])
            and Decimal(f["Amount"]) == amount
            and 0 < amount <= doc.remaining
        )
        doc.remaining -= amount
        doc.version += 1
        return issue(
            db,
            r,
            "allocation",
            o["Payment reference"],
            "posted",
            {"debit": "Cash", "credit": "Receivables"},
            amount,
            doc.id,
        )
    lock(db, "outlet:" + r.outlet)
    batch = db.scalar(
        select(Batch)
        .filter_by(outlet=r.outlet, code=o["Batch reference"])
        .with_for_update()
    )
    check(batch and batch.state == "released" and not batch.held and not batch.recalled)
    assert batch
    lot = stores.purchase(db, r.outlet, batch.source)
    bulk = (lot.cost * batch.used_g / lot.grams).quantize(
        Decimal(".01"), rounding=ROUND_HALF_UP
    )
    check(
        not lot.recalled
        and Decimal(f["Good packs"]) == batch.units
        and Decimal(f["Consumed bulk cost"]) == bulk
        and bulk > 0
    )
    ref = "packing/" + batch.code
    common = f | {
        "debit": "Finished goods",
        "centre": o["Cost centre"],
        "month": today().isoformat()[:7],
    }
    parent, _ = issue(
        db, r, "journal", ref, "posted", common | {"credit": "Bulk stock"}, bulk
    )
    for label, account in (
        ("Material cost", "Operating expense"),
        ("Labour cost", "Salaries"),
    ):
        amount = Decimal(f[label])
        check(amount >= 0, 422)
        if amount:
            operations.create(
                db,
                r.outlet,
                r.maker,
                "journal",
                ref + "/" + label,
                common | {"credit": account},
                amount,
                "posted",
                parent,
                reviewer=r.reviewer,
            )
    return parent, "Batch cost allocated"


def production(db: Session, r: WorkspaceRecord, reason: str) -> Result:
    f, o = r.fields, r.options
    batch = UUID(o["Batch ID"])
    version = int(o["Slot version"])
    day = date.fromisoformat(f["Date"])
    if r.code == "UX-08-012":

        def minute(label: str) -> int:
            value = time.fromisoformat(f[label])
            check(not value.second and not value.microsecond, 422)
            return value.hour * 60 + value.minute

        slot = packaging.schedule(
            db,
            r.maker,
            r.outlet,
            ScheduleBatch(
                key=uuid4(),
                reason=reason,
                batch=batch,
                worker=UUID(o["Worker ID"]),
                machine=o["Machine"],
                version=version,
                day=day,
                start_minute=minute("Machine start"),
                end_minute=minute("Machine stop"),
            ),
        )
        return slot.id, "Production slot reserved"
    lock(db, "outlet:" + r.outlet)
    current = db.get(Slot, batch)
    check(current and current.day == day and Decimal(f["Crew size"]) == 1)
    minutes = Decimal(f["Labour hours"]) * 60
    check(minutes == int(minutes), 422)
    result = desk.command(
        db,
        r.maker,
        r.outlet,
        Labour(
            key=uuid4(),
            reason=reason,
            action="labour",
            batch=batch,
            version=version,
            minutes=int(minutes),
            hourly=Decimal(f["Hourly wage"]),
        ),
    )
    return result.id, "Labour posted to supply ledger"


def inventory(db: Session, r: WorkspaceRecord, reason: str) -> Result:
    f, o = r.fields, r.options
    if r.code == "UX-06-015":
        _, grams = published_pack(db, r.outlet, f["Product"], o["Pack SKU"])
        units = int(f["Units"])
        po = supply.command(
            db,
            r.maker,
            r.outlet,
            Order(
                action="order",
                key=uuid4(),
                reason=reason,
                reference=f["Reference"],
                supplier=UUID(o["Supplier ID"]),
                slug=f["Product"],
                grams=grams * units,
                cost=Decimal(f["Wholesale price"]) * units,
            ),
        )
        return po.id, "Purchase order raised"
    lock(db, "outlet:" + r.outlet)
    lot = stores.purchase(db, r.outlet, UUID(o["Purchase ID"]))
    dest = db.get(StorageBin, (r.outlet, f["Location"]))
    check(
        dest
        and dest.capacity == Decimal(f["Bin capacity kg"]) * 1000
        and lot.code == f["SKU"]
        and stores.occupied(db, lot) == Decimal(f["Weight allocated kg"]) * 1000
    )
    move = supply.relocate(
        db,
        r.maker,
        r.outlet,
        Relocate(
            key=uuid4(),
            reason=reason,
            order=lot.id,
            source_bin=o["Source bin"],
            destination_bin=f["Location"],
        ),
    )
    return move.id, "Lot relocated to " + f["Location"]


def perform(db: Session, r: WorkspaceRecord, reason: str) -> Result:
    k, f, o = r.code[3:], r.fields, r.options
    if k in ("08-012", "08-019"):
        return production(db, r, reason)
    if k == "05-015":
        return schedule(db, r)
    if k in ("05-026", "05-028", "06-038"):
        return artwork(db, r)
    if k in ("05-036", "06-043", "15-001"):
        return support(db, r)
    if k in ("06-034", "08-018"):
        return finance(db, r)
    if k in ("06-015", "09-009"):
        return inventory(db, r, reason)
    if k == "06-012":
        lock(db, "partners:" + r.outlet)
        a = db.get(Agreement, UUID(o["Agreement ID"]), with_for_update=True)
        check(
            a
            and a.outlet == r.outlet
            and a.kind == "trade"
            and enabled(db, a)
            and a.version == int(o["Agreement version"])
        )
        assert a
        check(
            a.terms["sku"] == f["SKU"]
            and a.terms["slug"] == f["Product"]
            and Decimal(a.terms["price"]) == Decimal(f["Purchase price"])
        )
        published_pack(db, r.outlet, f["Product"], f["SKU"])
        return issue(db, r, "trade_sheet", f"{a.id}/{a.version}", "priced", f | o)
    if k == "06-040":
        check(
            f["Outlet"] == r.outlet
            and Decimal(f["Score"]) >= Decimal(f["Pass threshold"])
            and date.fromisoformat(f["Date"]) <= today()
        )
        return issue(db, r, "inspection", f["Inspection"], "closed", f | o)
    if k == "10-011":
        order = UUID(o["Order ID"])
        dispatch.advance(
            db,
            r.maker,
            order,
            r.outlet,
            Fulfill(
                action="assign",
                version=int(o["Shipment version"]),
                key=uuid4(),
                reason=reason,
                courier=o["Courier"],
                tracking=o["Tracking"],
                driver=UUID(o["Driver ID"]),
            ),
        )
        return order, "Route assigned"
    if k == "12-002":
        check(o["Decision"] in ("approve", "deny"), 422)
        item = repo.item(db, r.outlet, UUID(o["Request ID"]))
        check(item.reference == f["Reference"] and item.maker != r.reviewer)
        result = operations.command(
            db,
            r.outlet,
            r.maker,
            WorkDecision(
                action="approve" if o["Decision"] == "approve" else "deny",
                key=uuid4(),
                reason=reason,
                item=item.id,
                version=int(o["Request version"]),
            ),
        )
        return result.id, "Request " + result.state
    if k == "14-004":
        lock(db, "outlet:" + r.outlet)
        campaign = db.get(
            Campaign, (r.outlet, o["Overlapping campaign"]), with_for_update=True
        )
        check(
            campaign
            and campaign.active
            and campaign.starts <= date.fromisoformat(f["End date"])
            and campaign.ends >= date.fromisoformat(f["Start date"])
        )
        stopped = controls.command(
            db,
            r.outlet,
            r.maker,
            Stop(
                key=uuid4(),
                reason=reason,
                action="stop",
                code=o["Overlapping campaign"],
            ),
        )
        return stopped.id, "Conflicting campaign stopped"
    if k in ("07-007", "12-056", "15-004", "15-011", "15-013", "15-014"):
        return safeguards.execute(db, r, reason)
    raise HTTPException(409)
