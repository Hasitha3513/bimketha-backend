"""Positive read outcomes against source records, distinct from posting."""

from uuid import UUID

from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_engagement import cmd, publish
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_partners import activate, sale
from test_records import approve, base, find, lookup, post, ready, step, write

from app.features.records.models import WorkspaceRecord


def check_read(f: Flow, code: str, expected: dict[str, str], **fields: str) -> None:
    (source,) = lookup(f, code)
    assert source["fields"].items() >= expected.items(), (code, source)
    row = ready(f, code, None, source, **fields)
    step(f, row, "apply", status=409)
    with Session(f.engine) as db:
        saved = db.get_one(WorkspaceRecord, UUID(row["id"]))
        assert saved.outlet == f.src and saved.code == "UX-" + code
        assert saved.state == "approved" and saved.result is None
        assert saved.reviewer and saved.reviewer != saved.maker
        assert saved.source == source and saved.fields.items() >= expected.items()


def test_counts(flow: Flow) -> None:
    f = flow
    check_read(f, "08-008", {"Material on hand": "12"}, Units="12")
    for code, field, value in [
        ("08-010", "Source batch", f.source),
        ("08-030", "Available grams", "1200"),
    ]:
        assert lookup(f, code)[0]["fields"][field] == value
    f.release()
    check_read(
        f,
        "07-024",
        {"SKU": "TEA1", "Shelf quantity": "9"},
        Units="9",
        **{"Requested units": "1"},
    )
    for code, field in [
        ("05-007", "Available inventory"),
        ("06-011", "Outlet stock"),
        ("09-011", "Unreserved stock"),
        ("09-014", "System qty"),
        ("09-020", "Free stock"),
        ("12-039", "Available units"),
    ]:
        assert lookup(f, code)[0]["fields"][field] == "9"
    assert not lookup(f, "09-012")  # On-hand stock is not a transfer.
    assert lookup(f, "12-008")[0]["fields"]["Current price"] == "1600"


def test_till_assignment(flow: Flow) -> None:
    f = flow
    for device in (None, "T1"):
        write(
            f,
            base(f) + "pos",
            action="configure",
            device=device,
            active=True,
            name="Desk",
            version=0,
        )
    shift = post(f, "07-003", Terminal="T1")
    check_read(
        f, "06-024", {"Terminal": "T1", "Expected cash": "10", "Opening cash": "10"}
    )
    assert lookup(f, "06-025")[0]["fields"]["Shift"] == shift
    assert lookup(f, "12-037")[0]["fields"]["Expected float"] == "10"


def test_attributed_order(flow: Flow) -> None:
    flow.release()
    order = sale(flow, activate(flow, "agent", rate=5))
    check_read(
        flow,
        "05-010",
        {"Order": order, "Eligible value": "1600", "Refunded portion": "0"},
    )


def test_reports(flow: Flow) -> None:
    f = flow
    journal = post(
        f,
        "13-004",
        None,
        None,
        **{"Debit account": "Bank", "Credit account": "Retail sales"},
    )
    assert lookup(f, "13-017")[0]["fields"]["Unposted journals"] == "1"
    approve(f, find(f, journal))
    check_read(f, "13-017", {"Unposted journals": "0"})
    check_read(f, "13-013", {"Debit total": "10", "Credit total": "10"})
    check_read(f, "13-014", {"Income": "10", "Expenses": "0"})
    check_read(f, "13-015", {"Assets": "10", "Liabilities": "0", "Equity": "10"})


def test_quiz_outcome(flow: Flow) -> None:
    origin = post(flow, "14-014", {"title": "Tea quiz", "content": "Tea lesson"})
    course = publish(flow, cmd(flow, "course", origin=origin, locale="en"))
    cmd(flow, "attempt", course, 2, 422, True, answer="Coffee")
    award = cmd(flow, "attempt", course, 2, member=True, answer="Tea")
    assert award["state"] == "awarded"
    cmd(flow, "attempt", course, 2, 409, True, answer="Tea")


def test_business_register() -> None:
    import csv
    import json
    from collections import Counter
    from pathlib import Path

    from app.features.records import plans, policy

    resources = Path("resource")
    with (resources / "backend-business.csv").open() as source:
        reader = csv.DictReader(source)
        rows = list(reader)
    assert len(rows) == len(policy.DIRECTORY) == 310
    assert {r["ID"] for r in rows} == policy.DIRECTORY.keys()
    assert Counter(r["Evidence class"] for r in rows) == {
        "Business effect": 20,
        "Verified read": 27,
        "Verified reference": 101,
        "Verified review": 162,
    }
    for row in rows:
        spec = policy.spec(row["ID"])
        kind = row["Evidence class"]
        assert row["Stage D execution"] == (
            "✓" if row["ID"][3:] in plans.INPUTS else ""
        )
        assert row["Workflow"] == spec["title"] and row["Task"] == spec["task"]
        assert row["Area"] == spec["group"] and row["Desk"] == spec["desk"]
        assert row["Reference or lookup"] == (spec["reference"] or spec["lookup"] or "")
        assert row["Correction"] == (spec["reversal"] or "")
        assert row["Apply verified"] == ("✓" if spec["action"] else "")
        assert spec["action"] == (kind == "Business effect")
        assert bool(spec["reference"]) == (kind == "Verified reference")
        assert bool(spec["lookup"] and not spec["action"]) == (kind == "Verified read")
        assert (kind == "Verified review") == (
            not (spec["reference"] or spec["lookup"] or spec["action"])
        )
        complete = kind in (
            "Business effect",
            "Verified read",
            "Verified reference",
            "Verified review",
        )
        assert row["Complete"] == ("✓" if complete else "")
        assert bool(row["Next check"]) != complete
        for location in row["Test"].split(" + "):
            file, name = location.split("::")
            assert "def " + name + "(" in Path(file).read_text()
    page = (resources / "backend-checklist.html").read_text()
    tables, _ = json.JSONDecoder().raw_decode(page.split("const data=", 1)[1])
    assert tables[3] == [reader.fieldnames, *[list(row.values()) for row in rows]]
