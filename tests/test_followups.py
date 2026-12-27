"""Verify proposal execution in each owning store."""

from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_controls import launch, run
from test_engagement import cmd
from test_inventory import Flow, W
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import ADDRESS, API, key, prepare, send
from test_partners import activate, post, terms
from test_payments import get
from test_records import approve, base, draft, op, step, write

from app.features.delivery.models import Shipment
from app.features.governance.models import Grant
from app.features.identity.models import BrowserSession, IdentityCase
from app.features.identity.service import digest
from app.features.inventory.commands import today
from app.features.operations.models import Case
from app.features.packaging.models import Slot
from app.features.promotions.models import Campaign
from app.features.records import decisions, plans
from app.features.records.models import Revision, WorkItem, WorkspaceRecord
from app.features.warehouse.models import Purchase, SupplyEntry

Row = dict[str, Any]


def cases(f: Flow) -> list[Row]:
    manager, _, member, driver = [get(f, "auth/me", i)["id"] for i in range(4)]
    expires = datetime.now(UTC) + timedelta(days=2)
    extra = BrowserSession(
        digest=digest(uuid4().hex), account=UUID(manager), expires=expires
    )
    with Session(f.engine) as db, db.begin():
        db.add_all(
            [
                extra,
                Grant(
                    account=UUID(member), outlet=f.src, role="manager", expires=expires
                ),
            ]
        )
        db.flush()
        session = str(extra.id)
    assert (
        f.c.delete(API + "auth/sessions/" + session, headers=f.headers(0)).status_code
        == 204
    )
    privacy = send(
        f, "auth/requests", 2, 201, outlet=f.src, reference=key(), kind="privacy-access"
    )
    send(
        f,
        "auth/reviews/" + f.src + "/" + privacy["id"],
        1,
        decision="approve",
        reason="approved",
    )
    consent = cmd(
        f, "consent", who=2, member=True, enabled=True, locale="en", version=0
    )
    trade = activate(
        f, "trade", price=400, minimum=1, days=7, credit=3500, slug="black", sku="TEA1"
    )
    post(f, terms(f, "agent", owner=manager, rate=5))
    original, duplicate = [
        run(f, "lead", name="Sample", due="2099-01-01", reference=x)["id"]
        for x in ("A", "B")
    ]
    launch(f, ends="2099-12-31")
    checkpoint = run(
        f, "settings", version=0, values={"locale": "si", "compact": True}
    )["details"]["checkpoint"]
    run(f, "settings", version=1, values={"locale": "ta", "compact": False})
    invoices = approve(
        f, op(f, "invoice", reference="INV1", party="Demo", amount="1250")
    )
    request = op(f, "bill", who=2, reference="BILL1", party="Sample", amount="700")
    tickets = [
        write(f, base(f) + "tickets", 2, action="ticket", subject=x, message="Help")[
            "id"
        ]
        for x in ("Agent", "Franchise", "Assign")
    ]
    f.post(W, "bin", code="B", capacity=2000)
    f.release()
    reserved = f.post(
        "packaging", "pack", order=f.order, sku="TEA1", units=1, code="B" + key()
    )
    address = send(f, "addresses", 2, key=key(), **ADDRESS)
    order = send(
        f, "orders", 2, 201, key=key(), quote_id=prepare(f, 2, address_id=address["id"])
    )["id"]
    pay = send(f, "payments", 2, 201, key=key(), order_id=order, method="sandbox")
    send(f, "payments/" + pay["id"] + "/simulate", 2)
    send(
        f,
        base(f) + "delivery/options",
        kind="courier",
        code="fast",
        name="Fast",
        rate="20",
        key=key(),
        enabled=True,
        version=0,
        reason="setup",
    )
    now = str(today())
    inputs: dict[str, tuple[list[str], dict[str, str]]] = {
        "05-015": ([], {}),
        "05-026": ([], {}),
        "05-028": (["@05-026"], {}),
        "05-036": (
            [tickets[0], "1", "Resolved agent"],
            {"Subject": "Agent", "Message": "Help"},
        ),
        "06-012": (
            [trade, "1"],
            {
                "SKU": "TEA1",
                "Product": "black",
                "Purchase price": "400",
                "Retail price": "750",
            },
        ),
        "06-015": (
            [f.vendor, "TEA1"],
            {"Reference": "PO-2", "Product": "black", "Wholesale price": "750"},
        ),
        "06-034": (
            [invoices["id"], str(invoices["version"]), "PAY1"],
            {
                "Reference": "INV1",
                "Amount": "750",
                "Invoice total": "1250",
                "Payment received": "750",
                "Date": now,
            },
        ),
        "06-038": (["@05-028"], {}),
        "06-040": (["Repaired door", "Check 24"], {"Outlet": f.src, "Date": now}),
        "06-043": (
            [tickets[1], "1", "Resolved franchise"],
            {"Subject": "Franchise", "Message": "Help"},
        ),
        "07-007": ([member, "1"], {"Reference": consent["id"]}),
        "08-012": (["M1", reserved, driver, "0"], {"Date": now}),
        "08-018": ([f.code, "A"], {"Good packs": "9", "Consumed bulk cost": "2060"}),
        "08-019": (
            [reserved, "1"],
            {"Date": now, "Crew size": "1", "Labour hours": "1", "Hourly wage": "500"},
        ),
        "09-009": (
            [f.order, "A"],
            {
                "Location": "B",
                "SKU": f.source,
                "Bin capacity kg": "2",
                "Weight allocated kg": "0.17",
            },
        ),
        "10-011": ([order, "0", "fast", "TRACK1", driver], {}),
        "12-002": ([request["id"], "1", "approve"], {"Reference": "BILL1"}),
        "12-056": ([duplicate, "1", original, "1"], {"Record": duplicate}),
        "14-004": (["TEA"], {}),
        "15-001": (
            [tickets[2], "1", manager],
            {"Ticket": tickets[2], "Assigned to": manager},
        ),
        "15-004": ([privacy["id"], "Receipt 24"], {"Reference": privacy["reference"]}),
        "15-011": ([session], {}),
        "15-013": ([checkpoint], {"Backup": checkpoint, "Date": now}),
        "15-014": (["@15-013"], {"Date": now}),
    }
    assert inputs.keys() == plans.INPUTS.keys() == decisions.HANDOFFS.keys()
    rows = []
    for code, (options, fields) in inputs.items():
        data = draft(f, code, dict(zip(plans.INPUTS[code], options, strict=True)))
        data["fields"].update(fields)
        data["evidence"] = "Verified fixture " + code
        rows.append(data)
    return rows


def approved(f: Flow, data: Row) -> Row:
    row = write(f, base(f) + "records", **data)
    assert row["assessment"]["allowed"], (data["code"], row["assessment"])
    sent = step(f, row, "submit")
    result: Row = step(
        f,
        sent,
        "review",
        1,
        decision="approve",
        verification={
            "evidence": row["evidence"],
            "summary": row["assessment"]["summary"],
        },
    )
    return result


def test_followups(flow: Flow) -> None:
    ids: dict[str, str] = {}
    for data in cases(flow):
        data["options"] = {k: ids.get(v, v) for k, v in data["options"].items()}
        row = approved(flow, data)
        assert row["result"] is None
        step(flow, row, "execute", 1, 403)
        step(flow, row, "execute", 3, 403)
        nonce = key()
        out = step(flow, row, "execute", key=nonce)
        assert out == step(flow, row, "execute", key=nonce)
        step(flow, row, "execute", status=409)
        step(flow, out, "execute", status=409)
        ids["@" + data["code"][3:]] = out["result"]
    persisted(flow)


def persisted(f: Flow) -> None:
    with Session(f.engine) as db:
        rows = {
            r.code[3:]: r
            for r in db.scalars(select(WorkspaceRecord).filter_by(outlet=f.src))
        }
        assert rows.keys() == plans.INPUTS.keys()
        for r in rows.values():
            assert (
                r.result
                and r.state == "executed"
                and r.version == 4
                and r.maker != r.reviewer
            )
            rev = db.scalars(
                select(Revision).filter_by(target=r.id).order_by(Revision.version)
            ).all()
            assert [event.snapshot["state"] for event in rev] == [
                "draft",
                "submitted",
                "approved",
                "executed",
            ]
            assert rev[3].actor == r.maker and rev[3].snapshot["result"] == str(
                r.result
            )

        def item(code: str) -> WorkItem:
            row = db.get_one(WorkItem, rows[code].result)
            assert row.outlet == f.src
            return row

        assert item("05-015").state == "booked"
        assert db.get_one(Slot, rows["08-012"].result).machine == "M1"
        assert item("05-026").state == "cleared"
        assert (
            item("05-028").id == item("06-038").id
            and item("06-038").state == "released"
            and "<svg" in item("05-028").details["svg"]
        )
        for code in ("05-036", "06-043"):
            assert (
                item(code).state == "resolved"
                and item(code).details["response"] == rows[code].options["Reply"]
            )
        assert item("06-012").details["Purchase price"] == "400"
        po = db.get_one(Purchase, rows["06-015"].result)
        assert (
            po.outlet == f.src
            and po.state == "ordered"
            and po.grams == 1000
            and po.cost == 7500
        )
        allocation = item("06-034")
        assert (
            allocation.amount == 750
            and allocation.state == "posted"
            and db.get_one(WorkItem, allocation.parent).remaining == 500
        )
        assert item("06-040").state == "closed"
        assert item("07-007").details["member"] == rows["07-007"].options["Member ID"]
        credits = {
            entry.details["credit"]: entry.amount
            for entry in db.scalars(
                select(WorkItem).filter_by(outlet=f.src, kind="journal", state="posted")
            )
        }
        assert credits == {"Bulk stock": 2060, "Operating expense": 10, "Salaries": 10}
        assert item("08-018").amount == 2060 and item("08-018").state == "posted"
        assert (
            db.get_one(SupplyEntry, rows["08-019"].result).details["cost"] == "500.00"
        )
        assert db.get_one(Purchase, rows["09-009"].result).bin == "B"
        ship = db.get_one(Shipment, rows["10-011"].result)
        assert (
            ship.tracking == "TRACK1"
            and str(ship.driver) == rows["10-011"].options["Driver ID"]
        )
        assert item("12-002").state == "approved"
        assert db.get_one(Case, rows["12-056"].result).state == "merged"
        assert not db.get_one(Campaign, (f.src, "TEA")).active
        assert item("15-001").details["assignee"] == str(rows["15-001"].maker)
        assert (
            db.get_one(IdentityCase, UUID(item("15-004").reference)).state
            == "fulfilled"
        )
        assert item("15-004").details["evidence"] == "Receipt 24"
        assert item("15-011").reference == rows["15-011"].options["Revoked session ID"]
        assert (
            item("15-013").details["rows"] == "1"
            and int(item("15-014").details["duration_ns"]) > 0
        )
        assert (
            db.scalars(select(Case).filter_by(kind="settings", outlet=f.src))
            .one()
            .details["values"]["locale"]
            == "ta"
        )


def test_execution_guards(flow: Flow) -> None:
    from concurrent.futures import ThreadPoolExecutor

    f = flow
    source = {row["code"][3:]: row for row in cases(f)}
    assert source.keys() == plans.GUIDE.keys()
    partial = draft(f, "06-015", {"Pack SKU": "TEA1"})
    row = write(f, base(f) + "records", **partial)
    step(f, row, "submit", status=422)
    step(f, row, "execute", status=409)
    visit = approved(f, source["05-015"])
    step(f, visit, "execute", 2, 403)
    restored = step(f, step(f, visit, "archive"), "restore")
    nonce = key()
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: step(f, restored, "execute", key=nonce), range(2))
    assert a == b
    step(f, approved(f, source["05-015"]), "execute", status=409)
    payment = source["06-034"]
    first = approved(f, payment)
    stale = approved(f, payment)
    step(f, first, "execute")
    step(f, stale, "execute", status=409)
    payment["options"]["Invoice version"] = str(
        int(payment["options"]["Invoice version"]) + 1
    )
    payment["fields"].update(
        {"Invoice total": "500", "Payment received": "500", "Amount": "500"}
    )
    step(f, approved(f, payment), "execute", status=409)
    with Session(f.engine) as db:
        assert (
            db.get_one(WorkItem, UUID(payment["options"]["Invoice ID"])).remaining
            == 500
        )
        assert not db.get_one(WorkspaceRecord, UUID(stale["id"])).result
    consent = approved(f, source["07-007"])
    cmd(f, "consent", who=2, member=True, enabled=False, locale="en", version=1)
    step(f, consent, "execute", status=409)
    tampered = approved(f, source["06-015"])
    with Session(f.engine) as db, db.begin():
        db.get_one(WorkspaceRecord, UUID(tampered["id"])).options = {
            "Supplier ID": key(),
            "Pack SKU": "TEA1",
        }
    step(f, tampered, "execute", status=409)
    other = approved(f, source["15-013"])
    with Session(f.engine) as db, db.begin():
        grant = db.scalars(
            select(Grant).filter_by(account=UUID(other["reviewer"]), outlet=f.src)
        ).one()
        grant.revoked = True
    step(f, other, "execute", status=403)


def test_cross_outlet_and_safety_limits(flow: Flow) -> None:
    f = flow
    source = {row["code"][3:]: row for row in cases(f)}
    ticket = write(
        f,
        "outlets/" + f.dest + "/tickets",
        2,
        action="ticket",
        subject="Agent",
        message="Help",
    )
    proposal = source["05-036"]
    proposal["options"]["Ticket ID"] = ticket["id"]
    step(f, approved(f, proposal), "execute", status=404)
    with Session(f.engine) as db:
        assert db.get_one(WorkItem, UUID(ticket["id"])).state == "open"
    # Merely supplying an inactive UUID is insufficient proof of a revocation.
    source["15-011"]["options"]["Revoked session ID"] = key()
    step(f, approved(f, source["15-011"]), "execute", status=409)
    source["06-012"]["options"]["Agreement version"] = "2"
    step(f, approved(f, source["06-012"]), "execute", status=409)
    source["08-018"]["fields"]["Consumed bulk cost"] = "100"
    step(f, approved(f, source["08-018"]), "execute", status=409)
    source["09-009"]["fields"]["Weight allocated kg"] = "0.16"
    step(f, approved(f, source["09-009"]), "execute", status=409)
    source["15-013"]["fields"]["Backup"] = key()
    step(f, approved(f, source["15-013"]), "execute", status=409)
    with Session(f.engine) as db:
        assert db.get_one(Purchase, UUID(f.order)).bin == "A"
        assert not db.scalar(select(WorkItem).filter_by(outlet=f.src, kind="journal"))
        assert not db.scalar(
            select(WorkspaceRecord).filter_by(outlet=f.src, state="executed")
        )
