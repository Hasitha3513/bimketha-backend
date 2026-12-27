"""Independent decisions on unlinked, manual evidence."""

import json
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key
from test_payments import get
from test_records import base, draft, step, write

from app.features.inventory.commands import today
from app.features.records import decisions, policy
from app.features.records.models import Revision, WorkItem, WorkspaceRecord

Row = dict[str, Any]


def cases(f: Flow) -> list[Row]:
    expected: dict[str, str] = json.loads(
        Path("tests/decision_results.json").read_text()
    )
    codes = {
        code
        for code in policy.DIRECTORY
        if not any(
            policy.spec(code)[field] for field in ("action", "lookup", "reference")
        )
    }
    assert codes == expected.keys() and len(codes) == 162
    assert set(decisions.HANDOFFS) <= {k[3:] for k in codes}
    rows = []
    for code, summary in expected.items():
        data = draft(f, code[3:])
        if "{days}" in summary:
            expiry = max(
                date.fromisoformat(v)
                for v in data["fields"].values()
                if v.startswith("2099-")
            )
            summary = summary.format(days=f"{(expiry - today()).days:,}")
        data["evidence"] = f"Sample register {code} / 001"
        rows.append(dict(data, expected=summary))
    return rows


def persisted(f: Flow, rows: list[Row]) -> None:
    expected = {r["code"]: r for r in rows}
    with Session(f.engine) as db:
        records = list(db.scalars(select(WorkspaceRecord).filter_by(outlet=f.src)))
        assert (
            len(records) == len(expected)
            and {r.code for r in records} == expected.keys()
        )
        assert not db.scalar(select(WorkItem).filter_by(outlet=f.src))
        for r in records:
            case = expected[r.code]
            assert (
                r.state == "approved"
                and r.version == 3
                and r.result is None
                and r.source is None
            )
            assert r.fields == case["fields"] and r.evidence == case["evidence"]
            assert r.assessment["summary"] == case["expected"], r.code
            sign = r.assessment["signoff"]
            assert (
                sign["proof"] == policy.spec(r.code)["proof"]
                and sign["submitted_version"] == 2
            )
            assert (sign["scope"] == "Proposal") == (r.code[3:] in decisions.HANDOFFS)
            events = list(
                db.scalars(
                    select(Revision).filter_by(target=r.id).order_by(Revision.version)
                )
            )
            assert [e.snapshot["state"] for e in events] == [
                "draft",
                "submitted",
                "approved",
            ]
            assert events[1].actor == r.maker != r.reviewer == events[2].actor
            assert events[2].command["data"]["verification"] == {
                "summary": case["expected"],
                "evidence": case["evidence"],
            }
            assert events[2].snapshot["assessment"] == r.assessment
            assert "signoff" not in events[1].snapshot["assessment"]


def test_manual_reviews(flow: Flow) -> None:
    rows = cases(flow)
    for case in rows:
        data = case.copy()
        expected = data.pop("expected")
        saved = write(flow, base(flow) + "records", **data)
        assert saved["assessment"]["summary"] == expected, case["code"]
        sent = step(flow, saved, "submit")
        proof = {"evidence": case["evidence"], "summary": expected}
        step(
            flow,
            sent,
            "review",
            1,
            409,
            decision="approve",
            verification=proof | {"summary": "mismatch"},
        )
        approved = step(flow, sent, "review", 1, decision="approve", verification=proof)
        step(flow, approved, "apply", status=409)
    persisted(flow, rows)


def test_manual_boundaries(flow: Flow) -> None:
    saved = write(flow, base(flow) + "records", **draft(flow, "05-015"))
    sent = step(flow, saved, "submit")
    proof = {"summary": sent["assessment"]["summary"], "evidence": sent["evidence"]}
    step(flow, sent, "review", 1, 422, decision="approve")
    step(
        flow,
        sent,
        "review",
        1,
        409,
        decision="approve",
        verification=proof | {"evidence": "unrelated"},
    )
    for actor in (0, 2, 3):
        step(flow, sent, "review", actor, 403, decision="approve", verification=proof)
    step(flow, sent, "review", 1, 422, decision="reject", verification=proof)
    rejected = step(flow, sent, "review", 1, decision="reject")
    assert "signoff" not in rejected["assessment"]
    edit = draft(flow, "05-015")
    edit["evidence"] = "rechecked"
    changed = step(flow, rejected, "edit", **edit)
    current = step(flow, changed, "submit")
    step(flow, current, "review", 1, 409, decision="approve", verification=proof)
    args: Row = {
        "key": key(),
        "decision": "approve",
        "verification": proof | {"evidence": "rechecked"},
    }
    result = step(flow, current, "review", 1, **args)
    assert result == step(flow, current, "review", 1, **args)
    archived = step(flow, result, "archive")
    history = get(flow, "records/" + archived["id"] + "/history", 1)
    assert history[-2]["snapshot"] == result
    assert archived["assessment"]["signoff"]["submitted_version"] == current["version"]


def test_independent_examples(flow: Flow) -> None:
    # Non-uniform amounts distinguish the operands and rounding direction.
    checks = [
        ("05-008", {"Rate": "8", "Eligible sales": "1250"}, 100),
        ("06-034", {"Invoice total": "1250", "Payment received": "750"}, 500),
        ("08-012", {"Machine start": "08:15", "Machine stop": "10:45"}, 2.5),
        ("09-016", {"Units valued": "3", "Weighted unit cost": "750"}, 2250),
        ("10-010", {"Recipients": "4", "Cost per hamper": "1250"}, 5000),
        (
            "11-001",
            {
                "Pending dispatch": "3",
                "In transit": "6",
                "Delivered": "7",
                "Failed delivery": "2",
            },
            11,
        ),
        ("12-018", {"Card balance": "2000", "Redemption": "750"}, 1250),
        ("13-011", {"Taxable base": "1250", "Tax rate": "8"}, 100),
        ("14-001", {"Campaign revenue": "1500", "Spend": "1000"}, 50),
    ]
    for code, fields, amount in checks:
        row = write(
            flow, base(flow) + "records", **draft(flow, code, None, None, **fields)
        )
        assert (
            row["assessment"]["allowed"]
            and float(row["assessment"]["amount"]) == amount
        ), (code, row["assessment"])
    for code, field, value in [
        ("05-002", "Registered code", "OTHER1"),
        ("07-007", "Customer consent", "Pending"),
        ("15-013", "Restore test", "Failed"),
    ]:
        row = write(
            flow,
            base(flow) + "records",
            **draft(flow, code, None, None, **{field: value}),
        )
        assert not row["assessment"]["allowed"], code
        step(flow, row, "submit", status=409)
