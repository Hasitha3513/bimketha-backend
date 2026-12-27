import csv
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_delivery import home
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import API, key, send
from test_partners import activate, handover, sale
from test_payments import checkout, get

from app.features.governance.models import Grant
from app.features.inventory.commands import today
from app.features.records import policy
from app.features.records.models import Revision, WorkItem, WorkspaceRecord

Row = dict[str, Any]
VECTORS: dict[str, list[str]] = json.loads(Path("tests/workspaces.json").read_text())


def base(f: Flow) -> str:
    return "outlets/" + f.src + "/"


def write(f: Flow, path: str, who: int = 0, status: int = 200, **data: Any) -> Any:
    return send(f, path, who, status, **{"key": key(), "reason": "fixture", **data})


def fields_map(values: Row) -> Row:
    return values


def draft(
    f: Flow,
    code: str,
    options: Row | None = None,
    source: Row | None = None,
    **values: Any,
) -> Row:
    code = "UX-" + code
    fields = {
        s["label"]: v
        for s, v in zip(policy.DIRECTORY[code]["fields"], VECTORS[code], strict=True)
    }
    return {
        "code": code,
        "fields": fields | values | (source["fields"] if source else {}),
        "options": options or {},
        "due": "2099-12-31",
        "evidence": "test",
        "source": source,
    }


def lookup(f: Flow, code: str) -> Any:
    return get(f, base(f) + "workspaces/UX-" + code + "/sources")


def step(
    f: Flow, r: Row, action: str, who: int = 0, status: int = 200, **extra: Any
) -> Any:
    return write(
        f,
        "records/" + r["id"] + "/" + action,
        who,
        status,
        version=r["version"],
        **extra,
    )


def ready(
    f: Flow,
    code: str,
    options: Row | None = None,
    source: Row | None = None,
    **values: Any,
) -> Any:
    r = write(f, base(f) + "records", **draft(f, code, options, source, **values))
    assert r["assessment"]["allowed"], r
    r = step(f, r, "submit")
    r = step(f, r, "review", 1, decision="approve")
    assert r["state"] == "approved" and r["result"] is None
    return r


def post(
    f: Flow,
    code: str,
    options: Row | None = None,
    source: Row | None = None,
    **values: Any,
) -> Any:
    r = ready(f, code, options, source, **values)
    result = step(f, r, "apply", int(code == "09-008"))
    assert result["state"] == "applied" and result["result"]
    return result["result"]


def test_directory(flow: Flow) -> None:
    f = flow
    specs = get(f, base(f) + "workspaces")
    rows = list(
        csv.DictReader(Path("resource/workspaces.csv").read_text().splitlines())
    )
    assert len(rows) == len(specs) == len(VECTORS) == 310
    assert (
        len(policy.ACTIONS) == 20
        and len(policy.LOOKUPS) == 36
        and len(policy.LOOKUPS.keys() & policy.ACTIONS.keys()) == 9
    )
    for r, s in zip(rows, specs, strict=True):
        assert r["id"] == s["code"] and r["workspace"] == s["title"]
        assert ("Action" in r["capability"]) == s["action"]
        assert ("Lookup" in r["capability"]) == bool(s["lookup"])
        if s["lookup"]:
            assert isinstance(lookup(f, r["id"][3:]), list)
    results = policy.evaluate([(code, v, None) for code, v in VECTORS.items()])
    invalid = policy.evaluate(
        [(code, ["", *v[1:]], None) for code, v in VECTORS.items()]
    )
    for code, good, bad in zip(VECTORS, results, invalid, strict=True):
        assert good and good["allowed"] and not bad, (code, good, bad)


def test_records(flow: Flow) -> None:
    f = flow
    path = base(f) + "records"
    data = draft(f, "05-002", Name="=bad", **fields_map({"Agent code": "invalid"}))
    write(f, path, 2, 403, **data)
    write(f, path, 1, 403, **data)
    write(f, path, status=422, **data, assessment={"allowed": True})
    r = write(f, path, **data)
    assert not r["assessment"]["allowed"]
    write(f, path, status=409, **data)
    no_proof = draft(f, "05-002")
    no_proof["evidence"] = ""
    step(f, write(f, path, **no_proof), "submit", status=409)
    step(f, r, "submit", status=409)
    data["fields"]["Agent code"] = "TEST01"
    r = step(f, r, "edit", **data)
    r = step(f, r, "submit")
    step(f, r, "review", 0, 403, decision="approve")
    step(f, r, "review", 2, 403, decision="approve")
    r = step(f, r, "review", 1, decision="reject")
    r = step(f, r, "edit", **data)
    r = step(f, r, "submit")
    r = step(
        f,
        r,
        "review",
        1,
        decision="approve",
        verification={"evidence": r["evidence"], "summary": r["assessment"]["summary"]},
    )
    step(f, r, "apply", status=409)
    r = step(f, step(f, r, "archive"), "restore")
    history = get(f, "records/" + r["id"] + "/history")
    assert (
        len(history) == r["version"] == 9
        and history[0]["snapshot"]["assessment"]["allowed"] is False
    )
    get(f, "records/" + r["id"] + "/history", 2, 403)
    assert "'=bad" in f.c.get(API + path + ".csv", headers=f.headers(0)).text
    get(f, path + ".csv", 1, 403)


def test_supply_actions(flow: Flow) -> None:
    f = flow
    supplier = post(f, "09-002", {"contact": "Office"})
    order = post(
        f,
        "09-006",
        {"supplier": supplier, "slug": "black", "grams": "50", "reference": "PO2"},
        Product="Tea",
    )
    src = lookup(f, "09-007")[0]
    assert src["id"] == order
    batch = key()
    post(
        f,
        "09-007",
        {"bin": "A"},
        src,
        **{"Supplier batch": batch, "Received kg": "0.5"},
    )
    post(f, "09-008", source=lookup(f, "09-008")[0])
    src = next(s for s in lookup(f, "08-013") if s["id"] == order)
    post(
        f,
        "08-013",
        {"batch": key(), "sku": "TEA1", "waste": "0", "rejects": "0"},
        src,
        **{"Grams per pack": "100", "Planned packs": "4", "Units": "4"},
    )
    write(f, base(f) + "records", status=409, **draft(f, "08-013", source=src))


def test_drawer(flow: Flow) -> None:
    f = flow
    write(f, base(f) + "pos", action="configure", name="Store", active=True, version=0)
    write(
        f,
        base(f) + "pos",
        action="configure",
        device="T1",
        name="Desk",
        active=True,
        version=0,
    )
    shift = post(f, "07-003", Terminal="T1")
    src = lookup(f, "07-021")[0]
    stale = ready(f, "07-022", source=lookup(f, "07-022")[0])
    assert post(f, "07-021", source=src) == shift
    step(f, stale, "apply", status=409)
    assert (
        post(
            f,
            "07-022",
            source=lookup(f, "07-022")[0],
            **fields_map({"Counted cash": "20"}),
        )
        == shift
    )
    assert not lookup(f, "07-021")


def op(
    f: Flow,
    action: str,
    item: Row | None = None,
    who: int = 0,
    status: int = 200,
    **extra: Any,
) -> Any:
    target = {"item": item["id"], "version": item["version"]} if item else {}
    return write(
        f, base(f) + "operations", who, status, action=action, **target, **extra
    )


def find(f: Flow, id: str) -> Any:
    return next(r for r in get(f, base(f) + "operations") if r["id"] == id)


def approve(f: Flow, r: Row) -> Any:
    op(f, "approve", r, status=403)
    return op(f, "post", op(f, "approve", r, 1))


def test_books(flow: Flow) -> None:
    f = flow
    r = ready(
        f, "13-004", **fields_map({"Debit account": "Bank", "Credit account": "Equity"})
    )
    assert get(f, base(f) + "operations") == []
    token = key()

    def apply(_: int) -> Any:
        return step(f, r, "apply", key=token)

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(apply, range(2))
    assert a == b and len(get(f, base(f) + "operations")) == 1
    step(f, r, "apply", status=409)
    j = find(f, a["result"])
    assert j["state"] == "pending"
    approved = op(f, "approve", j, 1)
    op(f, "approve", j, 1, 409)
    assert lookup(f, "13-013")[0]["fields"]["Debit total"] == "0"
    op(f, "post", approved)
    op(f, "post", approved, status=409)
    with pytest.raises(DBAPIError), Session(f.engine) as db, db.begin():
        db.execute(
            update(WorkItem).where(WorkItem.id == approved["id"]).values(amount=500)
        )
    for kind, code in [
        ("invoice", "13-005"),
        ("bill", "13-006"),
        ("invoice", "13-008"),
    ]:
        approve(f, op(f, kind, reference=key(), party="Demo", amount="10"))
        doc = lookup(f, code)[0]
        allocation = post(f, code, source=doc)
        assert not lookup(f, code)
        approve(f, find(f, allocation))
    options = {"month": "2026-01", "centre": "A"}
    approve(f, find(f, post(f, "13-010", options)))
    post(f, "13-012", options)
    with Session(f.engine) as db:
        effects = db.execute(
            select(WorkspaceRecord.code, WorkItem.state)
            .join(WorkItem, WorkItem.origin == WorkspaceRecord.id)
            .where(
                WorkspaceRecord.outlet == f.src, WorkspaceRecord.result == WorkItem.id
            )
        ).all()
        assert sorted(effects) == [
            ("UX-13-" + number, "active" if number == "012" else "posted")
            for number in ("004", "005", "006", "008", "010", "012")
        ]
    assert get(f, base(f) + "finance/statements")["totals"]["Debit"] == "30.00"
    assert lookup(f, "13-013")[0]["fields"] == {
        "Debit total": "30",
        "Credit total": "30",
    }


def test_people(flow: Flow) -> None:
    f = flow
    emp = post(
        f,
        "06-009",
        {"rate": "100"},
        Outlet=f.src,
        **fields_map({"Assigned outlet": f.src}),
    )
    op(f, "hire", find(f, emp))
    with Session(f.engine) as db:
        assert db.get_one(WorkItem, emp).state == "active"
    day = str(today())
    shift = op(f, "shift", employee=emp, day=day)
    op(f, "leave", status=409, employee=emp, day=day)
    op(f, "present", shift)
    leave = op(f, "leave", employee=emp, day="2099-01-01")
    op(f, "approve", leave, status=403)
    op(f, "deny", leave, 1)
    payroll = op(f, "payroll", employee=emp, month=day[:7], extra="5", deductions="2")
    assert approve(f, payroll)["amount"] == "103.00"
    op(f, "payroll", status=409, employee=emp, month=day[:7], extra="0", deductions="0")
    op(f, "exit", find(f, emp))
    op(f, "shift", status=409, employee=emp, day="2099-01-02")


def test_support(flow: Flow) -> None:
    f = flow
    path = base(f) + "tickets"
    t = write(f, path, 2, action="ticket", subject="Help", message="Example")
    assert not get(f, path)
    source = lookup(f, "15-002")[0]
    r = ready(f, "15-002", source=source, Response="Ready")
    assert step(f, r, "apply")["result"] == t["id"]
    step(f, r, "apply", status=409)
    write(
        f,
        base(f) + "records",
        status=409,
        **draft(f, "15-002", source=source, Response="Again"),
    )
    assert get(f, path, 2)[0]["details"]["response"] == "Ready"
    assert not get(f, path, 3)
    assert not lookup(f, "15-002")


def test_drafts_and_revocation(flow: Flow) -> None:
    f = flow
    options = {
        "slug": "black",
        "sku": "TEA1",
        "valid": "2099-12-31",
        "discount": "0",
        "freight": "0",
        "consent": "Confirmed",
    }
    post(f, "10-005", options, Product="Tea", **fields_map({"Quoted rate": "1600"}))
    post(f, "05-031", options, Product="Tea", **fields_map({"Quote amount": "16000"}))
    post(f, "14-012", {"question": "Q", "answer": "A"})
    post(f, "14-014", {"title": "T", "content": "L"})
    r = ready(f, "14-012", {"question": "Q2", "answer": "A"})
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Grant)
            .where(Grant.outlet == f.src, Grant.role == "reviewer")
            .values(revoked=True)
        )
    step(f, r, "apply", status=403)
    assert all(i["state"] == "draft" for i in get(f, base(f) + "operations"))


def test_all_manual_drafts(flow: Flow) -> None:
    f = flow
    for code in VECTORS:
        saved = write(f, base(f) + "records", **draft(f, code[3:]))
        assert saved["assessment"]["allowed"] and saved["state"] == "draft"
    assert len(get(f, base(f) + "records")) == 310


def test_assignment(flow: Flow) -> None:
    f = flow
    path = base(f) + "records"
    reviewer = get(f, "auth/me", 1)["id"]
    write(
        f, path, status=403, assignee=get(f, "auth/me", 2)["id"], **draft(f, "05-002")
    )
    r = write(f, path, assignee=reviewer, **draft(f, "05-002"))
    r = step(f, r, "submit")
    r = step(f, r, "withdraw")
    r = step(f, r, "submit")
    assert r["assignee"] == reviewer
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Grant)
            .where(Grant.account == reviewer)
            .values(expires=datetime.now(UTC) - timedelta(days=1))
        )
    step(f, r, "review", 1, 403, decision="approve")
    with pytest.raises(DBAPIError), Session(f.engine) as db, db.begin():
        db.execute(
            update(Revision).where(Revision.target == r["id"]).values(version=1000)
        )


def test_partner_sources(flow: Flow) -> None:
    f = flow
    f.release()
    order = sale(f, activate(f, "agent", rate=5))
    assert lookup(f, "05-010")[0]["id"] == order
    assert lookup(f, "05-001")[0]["fields"]["Pending commission"] == "80"
    handover(f, order)
    assert lookup(f, "05-019")[0]["fields"]["Withdrawable balance"] == "80"
    assert lookup(f, "12-026")[0]["fields"]["Cleared commission"] == "80"
    assert any(s["fields"]["Available points"] == "16" for s in lookup(f, "07-008"))


def test_dispatched(flow: Flow) -> None:
    home(flow)
    assert not lookup(flow, "11-007")  # Dispatch alone cannot prove delivery.
    assert not lookup(flow, "12-013")  # Dispatched orders need the returns workflow.


def test_payment_source(flow: Flow) -> None:
    order = checkout(flow)
    send(flow, "payments", status=201, order_id=order, method="cash", key=key())
    assert not lookup(flow, "12-011")  # Cash has no bank receipt.
