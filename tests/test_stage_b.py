"""Live review worksheets, with no posting authority."""

from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import CAT, Shop
from test_catalog import shop as shop  # noqa: PLC0414
from test_delivery import home, pay
from test_delivery import step as deliver
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_partners import activate, handover, sale
from test_payments import get
from test_records import base, draft, lookup, post, step, write

from app.features.packaging.models import Batch
from app.features.records.models import WorkspaceRecord


def transit(f: Flow, batch: str) -> str:
    original = f.c.cookies["__Host-bimketha"]
    f.c.cookies.clear()
    f.c.cookies.set("__Host-bimketha", f.tokens[2])
    try:
        destination = Shop(f.c, f.dest)
        f.c.post(destination.cat, json=CAT).raise_for_status()
        destination.release()
    finally:
        f.c.cookies.clear()
        f.c.cookies.set("__Host-bimketha", original)
    transfer = f.post(
        "inventory", "transfer", batch=batch, units=1, destination=f.dest, quote="1600"
    )
    f.post("inventory", "accept", who=2, allocation=transfer)
    f.post("inventory", "dispatch", allocation=transfer)
    return transfer


def seed(f: Flow) -> dict[str, tuple[dict[str, str], str]]:
    order = home(f)
    deliver(f, order, 4, "deliver", proof="handover-01")
    handover(f, sale(f, activate(f, "agent", rate=5)))
    pay(f, send(f, "orders", status=201, key=key(), quote_id=prepare(f, units=1))["id"])
    bank = send(f, "orders", status=201, key=key(), quote_id=prepare(f, units=1))["id"]
    send(
        f,
        "payments",
        status=201,
        key=key(),
        order_id=bank,
        method="transfer",
        receipt_total="1600.00",
        reference="BANK-12",
        evidence="Demo slip",
    )
    for device in [None, "T1"]:
        write(
            f,
            base(f) + "pos",
            action="configure",
            device=device,
            name="Desk",
            active=True,
            version=0,
        )
    post(f, "07-003", Terminal="T1")
    with Session(f.engine) as db:
        batch = str(db.scalars(select(Batch.id).filter_by(outlet=f.src)).one())
    transit(f, batch)
    assert f.free() == 3
    return {
        "05-001": ({}, "80"),
        "05-007": ({"Sample allocation": "1"}, "2"),
        "05-019": ({"Bank account": "Sandbox alias"}, "70"),
        "06-011": ({"Order quantity": "1"}, "2"),
        "06-025": ({}, "0"),
        "07-008": ({"Redeemed points": "10", "Points": "10"}, "38"),
        "08-010": ({"Planned units": "1"}, "100"),
        "08-030": ({"Unit fill grams": "100"}, "1"),
        "09-011": ({"Requested units": "1", "Units": "1"}, "2"),
        "09-012": ({}, "in transit"),
        "09-014": ({"Counted qty": "3"}, "-2"),
        "09-020": (
            {
                "Daily demand": "2",
                "Lead days": "3",
                "Safety stock": "2",
                "Inbound units": "1",
            },
            "4",
        ),
        "11-007": (
            {"OTP": "", "Photo": "", "Recipient": "Sample recipient"},
            "Delivery evidence linked",
        ),
        "12-008": ({"Proposed discount": "10"}, "1440"),
        "12-011": ({}, "0"),
        "12-013": ({"Requested refund": "100"}, "1500"),
        "12-026": ({}, "70"),
        "12-037": ({}, "0"),
        "12-039": ({"Requested units": "1", "Units": "1"}, "2"),
    }


def submissions(f: Flow) -> list[dict[str, Any]]:
    cases = seed(f)
    rows = []
    for code, (overrides, expected) in cases.items():
        sources = lookup(f, code)
        assert sources, code
        source = max(
            sources,
            key=lambda s: int(
                s["fields"].get(
                    "Available points", s["fields"].get("Captured amount", "0")
                )
            ),
        )
        data = draft(f, code, None, source, **overrides)
        data["evidence"] = "Reviewed fixture " + code
        if code in ("09-012", "11-007"):
            data["evidence"] = source["id"]
        path = base(f) + "records"
        write(f, path, status=409, **{**data, "source": {**source, "version": "stale"}})
        row = write(f, path, **data)
        a = row["assessment"]
        assert a["allowed"] and a["source_id"] == source["id"], (code, a)
        assert (
            a.get("amount") == expected
            or expected in a["summary"]
            and "amount" not in a
        ), (code, a)
        rows.append(step(f, row, "submit"))
    return rows


def persisted(f: Flow, rows: list[dict[str, Any]]) -> None:
    assert len(rows) == 19
    with Session(f.engine) as db:
        for row in rows:
            record = db.get_one(WorkspaceRecord, UUID(row["id"]))
            assert record.state == "approved" and record.result is None
            assert record.reviewer and record.reviewer != record.maker
            assert record.version == 3 and record.outlet == f.src
            assert (
                record.assessment == row["assessment"]
                and record.source == row["source"]
            )
            assert record.evidence == row["evidence"] and record.fields == row["fields"]


def test_live_reviews(flow: Flow) -> None:
    f = flow
    rows = submissions(f)
    for row in rows:
        step(f, row, "review", status=403, decision="approve")
        reviewed = step(f, row, "review", 1, decision="approve")
        step(f, reviewed, "apply", status=409)
        assert reviewed in get(f, base(f) + "records?code=" + row["code"])
    persisted(f, rows)


def test_changed_source(flow: Flow) -> None:
    f = flow
    src = lookup(f, "08-010")[0]
    path = base(f) + "records"
    plan = draft(f, "08-010", None, src, **{"Planned units": "13"})
    rejected = write(f, path, **plan)
    assert not rejected["assessment"]["allowed"]
    step(f, rejected, "submit", status=409)
    plan["fields"]["Planned units"] = "2"
    row = step(f, write(f, path, **plan), "submit")
    f.release()
    step(f, row, "review", 1, 409, decision="approve")
    step(f, row, "review", 1, decision="reject")
    get(f, base(f) + "workspaces/UX-08-010/sources", 2, 403)


def test_refund_balance(flow: Flow) -> None:
    from test_payments import checkout

    f = flow
    payment = pay(f, checkout(f))
    original = lookup(f, "12-013")[0]
    draft_row = write(f, base(f) + "records", **draft(f, "12-013", source=original))
    credit = send(
        f, "payments/" + payment + "/refunds", key=key(), line=0, units=1, reason="test"
    )
    assert not lookup(f, "12-013")
    for action in ["approve_refund", "post_refund"]:
        send(
            f,
            base(f) + "payments/" + payment + "/review",
            1,
            action=action,
            refund_id=credit["id"],
            reason="fixture",
        )
    step(f, draft_row, "submit", status=409)
    updated = lookup(f, "12-013")[0]
    assert updated["fields"]["Already refunded"] == "1600"
    excess = write(
        f,
        base(f) + "records",
        **draft(f, "12-013", None, updated, **{"Requested refund": "1601"}),
    )
    assert not excess["assessment"]["allowed"]
    step(f, excess, "submit", status=409)


def test_transfer_receipt(flow: Flow) -> None:
    f = flow
    transfer = transit(f, f.release())
    source = lookup(f, "09-012")[0]
    data = draft(f, "09-012", source=source)
    path = base(f) + "records"
    row = write(f, path, **data)
    step(f, row, "submit", status=422)
    data["evidence"] = transfer
    row = step(f, row, "edit", **data)
    submitted = step(f, row, "submit")
    f.post("inventory", "receive_transfer", who=2, allocation=transfer)
    assert not lookup(f, "09-012")
    step(f, submitted, "review", 1, 409, decision="approve")


def test_till_exceptions(flow: Flow) -> None:
    f = flow
    for device in (None, "T1"):
        write(
            f,
            base(f) + "pos",
            action="configure",
            device=device,
            name="Desk",
            active=True,
            version=0,
        )
    post(f, "07-003", Terminal="T1")
    for code, field in [("06-025", "Actual cash"), ("12-037", "Counted float")]:
        source = lookup(f, code)[0]
        data = draft(f, code, None, source, **{field: "9"})
        row = write(f, base(f) + "records", **data)
        assert not row["assessment"]["allowed"]
        assert abs(int(row["assessment"]["amount"])) == 1
        step(f, row, "submit", status=409)
