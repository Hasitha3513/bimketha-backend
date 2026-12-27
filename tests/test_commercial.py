from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import delete, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_partners import activate, owner
from test_payments import get

from app.features.commercial.domain import evaluate
from app.features.commercial.models import CommercialLog
from app.features.commercial.schemas import SUBJECTS, CommercialPlan, CommercialSample
from app.features.governance.models import Grant

DAY = "2026-05-31"
SAMPLE: dict[str, Any] = {"base": "1200", "refund": "0", "day": DAY}
BANDS = [
    {"start": 0, "rate": 0},
    {"start": 100000, "rate": "0.5"},
    {"start": 250000, "rate": 1},
]


def path(f: Flow, d: str) -> str:
    return f"outlets/{f.src}/commercial/{d}"


def plan(d: str, mode: str = "guidance", **extra: Any) -> dict[str, Any]:
    return {
        "decision": d,
        "mode": mode,
        "name": "Synthetic",
        "reference": "Fixture",
        "starts": "2026-01-01",
        "ends": "2026-12-31",
        "terms": {k: "Test" for k in SUBJECTS[d][1]},
        **extra,
    }


def write(
    f: Flow, d: str, action: str, v: int, who: int = 0, status: int = 200, **extra: Any
) -> Any:
    payload = {"key": key(), "version": v, "action": action, "reason": "Test", **extra}
    if action not in ("draft", "freeze"):
        payload["evidence"] = "Sample reference"
    return send(f, path(f, d), who, status, **payload)


def apply(f: Flow, d: str, p: dict[str, Any], v: int = 0) -> Any:
    draft = write(f, d, "draft", v, plan=p)
    sub = write(f, d, "submit", v + 1, target=draft["id"])
    approval = write(f, d, "approve", v + 2, 1, target=sub["id"])
    return write(f, d, "apply", v + 3, target=approval["id"])


@pytest.mark.parametrize(
    ("d", "mode", "fields", "base", "expected"),
    [
        ("D01", "fixed", {"fixed": 50, "minimum": 100}, 90, "0.00"),
        ("D01", "threshold", {"fixed": 50, "threshold": 100}, 100, "50.00"),
        ("D01", "monthly_target", {"fixed": 50, "threshold": 100}, 90, "0.00"),
        ("D01", "whole", {"bands": BANDS}, 300000, "3000.00"),
        ("D01", "progressive", {"bands": BANDS}, 300000, "1250.00"),
        ("D01", "percent", {"rate": "5", "cap": 40}, 1200, "40.00"),
        ("D02", "combined", {"fixed": 2000, "rate": 5}, 100000, "7000.00"),
        ("D02", "free", {}, 1000, "0.00"),
        ("D02", "fixed", {"fixed": 20, "minimum": 100}, 20, "100.00"),
        ("D03", "inclusive", {"rate": 10}, 1100, "100.00"),
        ("D03", "exclusive", {"rate": "10"}, 1000, "100.00"),
        ("D03", "exclusive", {"rate": "0.50"}, 1, "0.01"),
        ("D03", "exempt", {}, 1000, "0.00"),
        ("D03", "zero", {}, 1000, "0.00"),
        ("D03", "disabled", {}, 1000, "0.00"),
    ],
)
def test_examples(
    d: str, mode: str, fields: dict[str, Any], base: int, expected: str
) -> None:
    calc = evaluate(
        CommercialPlan.model_validate(plan(d, mode, **fields)),
        CommercialSample.model_validate({**SAMPLE, "base": base}),
    )
    assert str(calc.amount) == expected
    if mode == "inclusive":
        assert calc.net == 1000 and calc.total == 1100
    if mode == "exclusive":
        assert calc.net == base and calc.total == base + calc.amount


def test_decisions(flow: Flow) -> None:
    f = flow
    for i in range(4, 15):
        d = f"D{i:02d}"
        desk = get(f, path(f, d))
        assert desk["sandbox"] and not desk["live_enabled"]
        assert desk["fields"] == SUBJECTS[d][1]
        write(f, d, "draft", 0, status=422, plan=plan(d, terms={}))
        write(f, d, "draft", 0, status=422, plan=plan(d, live=True))
        result = apply(f, d, plan(d))
        assert result["action"] == "apply"
        write(f, d, "draft", 4, plan=plan(d, name="Future"))
        assert (
            get(f, path(f, d) + "?as_of=" + DAY)["effective_guidance"] == result["id"]
        )
        assert get(f, path(f, d) + "?as_of=2027-01-01")["effective_guidance"] is None
        assert not get(f, path(f, d))["live_enabled"]
        send(f, path(f, d) + "/preview", status=422, plan=plan(d), sample=SAMPLE)


def test_review_controls(flow: Flow) -> None:
    f = flow
    d = "D03"
    p = plan(d, "exclusive", rate=5)
    get(f, path(f, d), 2, 403)
    write(f, d, "draft", 0, 1, 403, plan=p)
    write(f, d, "draft", 0, 3, 403, plan=p)
    k = key()
    row = write(f, d, "draft", 0, key=k, plan=p)
    assert write(f, d, "draft", 0, key=k, plan=p) == row
    write(f, d, "draft", 0, status=409, key=k, plan=plan(d, "exempt"))
    write(f, d, "submit", 0, status=409, target=row["id"])
    write(f, d, "apply", 1, status=409, target=row["id"])
    sub = write(f, d, "submit", 1, target=row["id"])
    write(f, d, "approve", 2, status=403, target=sub["id"])
    write(f, d, "reject", 2, 1, target=sub["id"])
    restored = write(f, d, "restore", 3, target=row["id"])
    assert restored["revision"] != row["revision"] and restored["plan"] == row["plan"]
    sub = write(f, d, "submit", 4, target=restored["id"])
    approval = write(f, d, "approve", 5, 1, target=sub["id"])
    with Session(f.engine) as db, db.begin():
        grant = db.scalar(
            select(Grant).where(
                Grant.account == UUID(approval["actor"]), Grant.outlet == f.src
            )
        )
        assert grant
        grant.revoked = True
    write(f, d, "apply", 6, status=403, target=approval["id"])
    write(f, d, "withdraw", 6, target=approval["id"])
    with pytest.raises(DBAPIError), Session(f.engine) as db, db.begin():
        db.execute(delete(CommercialLog).where(CommercialLog.outlet == f.src))
    assert len(get(f, path(f, d))["events"]) == 7


def test_tax_snapshots(flow: Flow) -> None:
    f = flow
    d = "D03"
    base = apply(f, d, plan(d, "exclusive", rate=10))
    specific = apply(
        f, d, plan(d, "inclusive", scope="product", target="black", rate=20), 4
    )
    sample: dict[str, Any] = {
        "sample": SAMPLE,
        "subject": "INV1",
        "period_start": DAY,
        "product": "black",
    }
    write(f, d, "freeze", 8, status=409, target=base["id"], **sample)
    frozen = write(f, d, "freeze", 8, target=specific["id"], **sample)
    assert frozen["calculation"]["net"] == "1000.00"
    write(f, d, "freeze", 9, status=409, target=specific["id"], **sample)
    apply(f, d, plan(d, "exempt", scope="product", target="black"), 9)
    url = path(f, d) + "/" + frozen["id"] + "/adjustment"
    assert send(f, url, **{**SAMPLE, "refund": "600"})["change"] == "-100.00"
    send(f, url, status=409, **{**SAMPLE, "base": 400})
    f.release()
    prepare(f, units=1)


@pytest.mark.parametrize(("d", "kind"), [("D01", "agent"), ("D02", "franchise")])
def test_partner_snapshot(flow: Flow, d: str, kind: str) -> None:
    f = flow
    activate(f, kind, rate=5)
    member = owner(f)
    p = plan(d, "percent", rate=5, scope=kind, target=member)
    result = apply(f, d, p)
    data = {
        "target": result["id"],
        "period_start": "2026-05-01",
        "subject": member,
        "sample": SAMPLE,
    }
    frozen = write(f, d, "freeze", 4, **data)
    assert frozen["calculation"]["amount"] == "60.00"
    write(f, d, "freeze", 5, status=409, **{**data, "period_start": "2026-05-15"})
    url = path(f, d) + "/mine"
    get(f, url, 3, 403)
    mine = get(f, url, 2)
    assert (
        len(mine) == 1
        and mine[0]["result"] == frozen["calculation"]
        and "evidence" not in mine[0]
    )


def test_invalid(flow: Flow) -> None:
    f = flow
    d = "D01"
    url = path(f, d) + "/preview"
    for p in [
        plan(d, "percent", rate=101),
        plan(d, "progressive", bands=BANDS[::-1]),
        plan(d, "whole", bands=BANDS[:1]),
        plan(d, "inclusive"),
        plan(d, "fixed", fixed=-1),
    ]:
        send(f, url, status=422, sample=SAMPLE, plan=p)
    p = plan(d, "percent", rate=5)
    send(f, url, status=409, sample={**SAMPLE, "day": "2027-01-01"}, plan=p)
    send(f, url, status=422, sample={**SAMPLE, "refund": 1201}, plan=p)
    assert send(f, url, sample=SAMPLE, plan=p)["amount"] == "60.00"
    assert not get(f, path(f, d))["events"]


def test_concurrent_draft(flow: Flow) -> None:
    f = flow

    def submit(rate: int) -> int:
        return f.c.post(
            "/api/v1/" + path(f, "D03"),
            headers=f.headers(0),
            json={
                "plan": plan("D03", "exclusive", rate=rate),
                "version": 0,
                "key": key(),
                "reason": "test",
                "action": "draft",
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, [10, 20])) == [200, 409]


def test_production_register(flow: Flow) -> None:
    import csv
    from pathlib import Path

    from app.features.commercial.schemas import SCOPES

    with Path("resource/production-decisions.csv").open() as source:
        rows = list(csv.DictReader(source))
    assert [r["Decision"] for r in rows] == list(SUBJECTS)
    for row in rows:
        code = row["Decision"]
        desk = get(flow, path(flow, code))
        assert desk["sandbox"] and not desk["live_enabled"]
        assert row["Subject"] == desk["title"]
        assert row["Required evidence"].split(" | ") == desk["fields"]
        assert row["Proposed scope"] == "Outlet · " + ", ".join(
            SCOPES.get(code, ["outlet guidance"])
        )
        assert row["Live enabled"] == "No" and row["Owner decision"] == "Open"
        assert not any(
            row[k]
            for k in (
                "Designated approver",
                "Approval evidence",
                "Effective date",
                "Policy revision",
            )
        )
        get(flow, path(flow, code), 2, 403)
