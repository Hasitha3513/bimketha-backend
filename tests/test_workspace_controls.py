from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import API, key
from test_payments import get
from test_records import (
    approve,
    base,
    draft,
    find,
    lookup,
    op,
    post,
    ready,
    step,
    write,
)

from app.features.governance.models import Grant
from app.features.inventory.commands import today
from app.features.packaging.models import Batch
from app.features.pos.models import Shift
from app.features.records import policy, routing
from app.features.records.models import Revision, WorkItem, WorkspaceRecord
from app.features.warehouse.models import Purchase, Supplier


def check_effect(db: Session, record: WorkspaceRecord) -> None:
    """Verify committed domain state before testing any reversal."""
    code = record.code[3:]
    target = record.result
    assert target and record.state == "applied"
    assert record.reviewer and record.reviewer != record.maker
    history = list(
        db.scalars(
            select(Revision).filter_by(target=record.id).order_by(Revision.version)
        )
    )
    assert [r.snapshot["state"] for r in history] == [
        "draft",
        "submitted",
        "approved",
        "applied",
    ]
    assert history[-1].snapshot["result"] == str(target)
    if code.startswith("07-"):
        shift = db.get_one(Shift, target)
        assert shift.opening == 10
        if code == "07-022":
            assert shift.closed and shift.counted == shift.expected == 10
        else:
            assert shift.closed is None
            assert shift.expected == (20 if code == "07-021" else 10)
    elif code == "08-013":
        batch = db.get_one(Batch, target)
        assert batch.state == "reserved" and batch.units == 4 and batch.size_g == 100
        assert batch.sku == "TEA1" and batch.code == record.options["batch"].upper()
    elif code == "09-002":
        supplier = db.get_one(Supplier, target)
        assert (
            supplier.name == record.fields["Supplier"] and supplier.contact == "Office"
        )
    elif code.startswith("09-"):
        purchase = db.get_one(Purchase, target)
        assert purchase.grams == 500 and purchase.cost == 100
        assert (
            purchase.state
            == {"09-006": "ordered", "09-007": "inspection", "09-008": "available"}[
                code
            ]
        )
        if code == "09-007":
            assert (
                purchase.code == record.fields["Supplier batch"].upper()
                and purchase.bin == "A"
            )
        if code == "09-008":
            assert purchase.remaining == 500
    else:
        item = db.get_one(WorkItem, target)
        assert (
            item.state
            == {
                "quote": "draft",
                "employee": "pending",
                "journal": "pending",
                "allocation": "pending",
                "budget": "active",
                "asset": "pending",
                "lesson": "draft",
                "quiz": "draft",
                "ticket": "resolved",
            }[item.kind]
        )
        if item.kind == "ticket":
            assert item.details["response"] == record.fields["Response"]
            assert item.details["response_record"] == str(record.id)
        else:
            assert item.origin == record.id


def apply_record(
    f: Flow,
    code: str,
    options: dict[str, str] | None = None,
    source: Any = None,
    **fields: Any,
) -> Any:
    row = ready(f, code, options, source, **fields)
    actor = int(code == "09-008")
    token = key()
    step(f, row, "apply", 2, 403)
    result = step(f, row, "apply", actor, key=token)
    assert step(f, row, "apply", actor, key=token) == result
    step(f, row, "apply", actor, 409)
    with Session(f.engine) as db:
        actual = db.get_one(WorkspaceRecord, UUID(result["id"]))
        assert actual.result == UUID(result["result"])
        assert routing.verify_effect(db, f.src, actual.code, actual.result, actual.id)
        check_effect(db, actual)
    return result


def reverse(f: Flow, r: Any, final: bool = False) -> None:
    prefix = "corrections/"
    if final:
        step(f, r, prefix + "request_reverse", status=409)
        return
    request = step(f, r, prefix + "request_reverse")
    step(f, request, prefix + "reverse", status=409)
    step(f, request, prefix + "approve_reverse", status=403)
    approved = step(f, request, prefix + "approve_reverse", 1)
    assert approved["state"] == "reversal_approved"
    token = key()
    result = step(f, approved, prefix + "reverse", key=token)
    assert result["state"] == "reversed" and result["result"] == r["result"]
    assert step(f, approved, prefix + "reverse", key=token) == result
    step(f, result, prefix + "request_reverse", status=409)


def test_register_reversal(flow: Flow) -> None:
    f = flow
    for device in [None, "T1", "T2"]:
        write(
            f,
            base(f) + "pos",
            action="configure",
            device=device,
            active=True,
            name="Desk",
            version=0,
        )
    reverse(f, apply_record(f, "07-003", Terminal="T2"))
    post(f, "07-003", Terminal="T1")
    reverse(f, apply_record(f, "07-021", source=lookup(f, "07-021")[0]))
    assert float(lookup(f, "07-022")[0]["fields"]["Expected cash"]) == 10
    reverse(f, apply_record(f, "07-022", source=lookup(f, "07-022")[0]), True)


def test_supply_reversal(flow: Flow) -> None:
    f = flow
    supplier = apply_record(f, "09-002", {"contact": "Office"})
    reverse(f, supplier, True)
    for stop in range(3):
        order = apply_record(
            f,
            "09-006",
            {
                "supplier": supplier["result"],
                "slug": "black",
                "grams": "50",
                "reference": key(),
            },
            Product="Tea",
        )
        if stop == 0:
            reverse(f, order)
            continue
        receipt = apply_record(
            f,
            "09-007",
            {"bin": "A"},
            lookup(f, "09-007")[0],
            **{"Supplier batch": key(), "Received kg": "0.5"},
        )
        if stop == 1:
            reverse(f, receipt)
            f.post("warehouse", "return_supplier", order=receipt["result"])
            continue
        inspection = apply_record(f, "09-008", source=lookup(f, "09-008")[0])
        source = next(x for x in lookup(f, "08-013") if x["id"] == order["result"])
        pack = apply_record(
            f,
            "08-013",
            {"batch": key(), "sku": "TEA1", "waste": "0", "rejects": "0"},
            source,
            **{"Grams per pack": "100", "Planned packs": "4", "Units": "4"},
        )
        reverse(f, pack)
        reverse(f, inspection)
        assert all(r["id"] != order["result"] for r in lookup(f, "08-013"))


def test_books_reversal(flow: Flow) -> None:
    f = flow
    journal = apply_record(
        f, "13-004", None, None, **{"Debit account": "Bank", "Credit account": "Equity"}
    )
    approve(f, find(f, journal["result"]))
    reverse(f, journal)
    assert float(lookup(f, "13-013")[0]["fields"]["Debit total"]) == 0
    for kind, code in [
        ("invoice", "13-005"),
        ("bill", "13-006"),
        ("invoice", "13-008"),
    ]:
        doc = approve(f, op(f, kind, reference=key(), party="Demo", amount="10"))
        src = next(r for r in lookup(f, code) if r["id"] == doc["id"])
        allocation = apply_record(f, code, source=src)
        approve(f, find(f, allocation["result"]))
        reverse(f, allocation)
        assert float(find(f, doc["id"])["remaining"]) == 10
    for code in ("13-010", "13-012"):
        reverse(f, apply_record(f, code, {"month": "2026-01", "centre": "Desk"}))


def test_drafts_reversal(flow: Flow) -> None:
    f = flow
    options = {
        "slug": "black",
        "sku": "TEA1",
        "valid": "2099-01-01",
        "discount": "0",
        "freight": "0",
        "consent": "Confirmed",
    }
    reverse(
        f, apply_record(f, "10-005", options, Product="Tea", **{"Quoted rate": "1600"})
    )
    reverse(
        f,
        apply_record(f, "05-031", options, Product="Tea", **{"Quote amount": "16000"}),
    )
    reverse(f, apply_record(f, "14-012", {"question": "Q", "answer": "A"}))
    reverse(f, apply_record(f, "14-014", {"title": "T", "content": "L"}))
    reverse(
        f,
        apply_record(
            f,
            "06-009",
            {"rate": "100"},
            None,
            Outlet=f.src,
            **{"Assigned outlet": f.src},
        ),
    )
    write(f, base(f) + "tickets", 2, action="ticket", subject="Test", message="Demo")
    reverse(
        f, apply_record(f, "15-002", source=lookup(f, "15-002")[0], Response="Ready")
    )
    assert get(f, base(f) + "tickets", 2)[0]["state"] == "open"


def test_staff_files(flow: Flow) -> None:
    f = flow
    employee = post(
        f,
        "06-009",
        {"rate": "100"},
        None,
        Outlet=f.src,
        Role="warehouse",
        **{"Assigned outlet": f.src},
    )
    person = op(f, "hire", find(f, employee))
    worker = get(f, "auth/me", 3)["id"]
    op(f, "bind", employee=employee, version=person["version"], account=worker)
    doc = op(f, "document", employee=employee, category="contract", evidence=key())
    mine = base(f) + "workforce/mine"
    assert {x["id"] for x in get(f, mine, 3)} == {employee, doc["id"]}
    assert not get(f, mine, 1) and not get(f, base(f) + "operations", 1)
    get(f, mine, 2, 403)
    get(f, base(f) + "workforce.csv", 1, 403)
    exported = f.c.get(API + base(f) + "workforce.csv", headers=f.headers(0))
    assert exported.status_code == 200 and doc["reference"] not in exported.text
    day = str(today())
    op(f, "present", op(f, "shift", employee=employee, day=day))
    leave = op(f, "leave", employee=employee, day="2098-01-01")
    op(f, "approve", leave, 1)
    payroll = op(f, "payroll", employee=employee, month=day[:7], extra=0, deductions=0)
    assert not any(r["kind"] == "payroll" for r in get(f, mine, 3))
    approve(f, payroll)
    assert any(r["kind"] == "payroll" for r in get(f, mine, 3))
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Grant)
            .filter_by(outlet=f.src, account=UUID(worker))
            .values(revoked=True)
        )
    get(f, mine, 3, 403)
    op(f, "exit", find(f, employee))
    op(f, "document", status=409, employee=employee, category="notice", evidence=key())


def test_typed_links(flow: Flow) -> None:
    f = flow
    assert set(routing.REVERSALS) == set(policy.ACTIONS)
    assert sum(bool(policy.spec(k)["reference"]) for k in policy.DIRECTORY) == 101
    path = base(f) + "records"
    data = draft(f, "06-010")
    write(f, path, status=404, business_id=key(), **data)
    r = write(f, path, **data)
    step(f, r, "submit", status=409)
    employee = post(
        f, "06-009", {"rate": "100"}, None, Outlet=f.src, **{"Assigned outlet": f.src}
    )
    op(f, "hire", find(f, employee))
    write(f, path, status=422, business_id=employee, **data)
    shift = op(f, "shift", employee=employee, day=str(today()))
    data["fields"].update(lookup(f, "06-010")[0]["fields"])
    linked = step(f, r, "edit", business_id=shift["id"], **data)
    assert linked["source"]["id"] == shift["id"]
    submitted = step(f, linked, "submit")
    op(f, "present", shift)
    step(f, submitted, "review", 1, 409, decision="approve")


def test_private_review_window(flow: Flow) -> None:
    f = flow
    path = base(f) + "records"
    row = write(
        f,
        path,
        **draft(
            f,
            "06-009",
            {"rate": "100"},
            None,
            Outlet=f.src,
            **{"Assigned outlet": f.src},
        ),
    )
    history = "records/" + row["id"] + "/history"
    assert not get(f, path, 1)
    get(f, history, 1, 403)
    row = step(f, row, "submit")
    assert get(f, path, 1)[0]["id"] == row["id"]
    assert get(f, history, 1)
    step(f, row, "review", 1, decision="approve")
    assert not get(f, path, 1)
    get(f, history, 1, 403)
    assert get(f, history, 0)
