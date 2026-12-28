"""Sandbox controls and comparisons preserve the original review."""

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_evidence import sign, submit
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import send
from test_payments import get
from test_records import base, draft, lookup, step, write

from app.features.records.models import WorkItem, WorkspaceRecord
from app.features.records.scenarios import ASSUMPTIONS, TERMS

Row = dict[str, Any]


def policy_path(f: Flow, c: str) -> str:
    return base(f) + "policies/sim-UX-" + c


def propose(f: Flow, c: str, version: int = 0) -> Row:
    fields = draft(f, c)["fields"]
    content = json.dumps({k: fields[k] for k in TERMS[c]})
    return dict(
        send(
            f,
            policy_path(f, c),
            status=201,
            version=version,
            content=content,
            reason="Synthetic test",
        )
    )


def authorize(f: Flow, c: str, r: Row) -> None:
    path = policy_path(f, c) + "/" + r["id"] + "/approve"
    send(f, path, 0, 403, reason="Self")
    send(f, path, 1, reason="Check")


def compare(
    f: Flow, c: str, fields: Row, source: Row, status: int = 200, who: int = 0
) -> Any:
    return send(
        f,
        base(f) + "workspaces/UX-" + c + "/scenario",
        who,
        status,
        source=source,
        fields=fields,
    )


def cases(f: Flow) -> list[Row]:
    rows = []
    for c in sorted(set(ASSUMPTIONS) | set(TERMS)):
        d = draft(f, c)
        if c in TERMS:
            r = propose(f, c)
            assert not lookup(f, c)
            authorize(f, c, r)
        else:
            signed = sign(f, submit(f, d))
            d["evidence"] = "Alternative inputs"
            field = "Zone end" if c == "11-003" else next(iter(ASSUMPTIONS[c]))
            d["fields"][field] = "20"
        (template,) = lookup(f, c)
        result = compare(f, c, d["fields"], template)
        assert result["allowed"], (c, result)
        if c in ASSUMPTIONS:
            assert signed["assessment"]["summary"] in result["source"]["label"]
            assert "10 → 20" in result["source"]["label"]
        d["source"] = result["source"]
        rows.append(d)
    return rows


def test_all_scenarios(flow: Flow) -> None:
    f = flow
    data = cases(f)
    assert len(data) == 29
    for d in data:
        c = d["code"][3:]
        for who in (1, 2, 3):
            compare(f, c, d["fields"], d["source"], 403, who)
            get(f, base(f) + "workspaces/" + d["code"] + "/sources", who, 403)
        saved = submit(f, d)
        signed = sign(f, saved)
        assert (
            signed["state"] == "approved"
            and not signed["result"]
            and signed["source"] == d["source"]
        )
        step(f, signed, "execute", status=409)
        if c in TERMS:
            authorize(f, c, propose(f, c, 1))
            write(f, base(f) + "records", status=409, **d)
            (updated,) = lookup(f, c)
            assert (
                compare(f, c, d["fields"], updated)["source"]["version"]
                != d["source"]["version"]
            )
        else:
            original = get(f, base(f) + "records?code=" + d["code"])
            parent = next(x for x in original if x["id"] == d["source"]["id"])
            assert (
                parent["state"] == "approved"
                and parent["fields"] == draft(f, c)["fields"]
            )
    with Session(f.engine) as db:
        assert not db.scalar(select(WorkItem).filter_by(outlet=f.src))
        assert (
            len(list(db.scalars(select(WorkspaceRecord).filter_by(outlet=f.src)))) == 42
        )


def test_policy_changes(flow: Flow) -> None:
    f = flow
    c = "12-024"
    authorize(f, c, propose(f, c))
    d = draft(f, c)
    fields = d["fields"]
    (t,) = lookup(f, c)
    compare(f, c, fields | {"Rate percent": "90"}, t, 409)
    write(f, base(f) + "records", status=409, **(d | {"source": t}))
    d["source"] = compare(f, c, fields, t)["source"]
    write(
        f,
        base(f) + "records",
        status=409,
        **(d | {"fields": fields | {"Eligible value": "999"}}),
    )
    sub = submit(f, d)
    propose(f, c, 1)
    assert lookup(f, c) == []
    sign(f, sub, 409)


def test_assumption_changes(flow: Flow) -> None:
    f = flow
    c = "12-059"
    d = draft(f, c)
    original = sign(f, submit(f, d))
    (t,) = lookup(f, c)
    fields = d["fields"]
    compare(f, c, fields, t, 422)
    fields["Daily capacity"] = "12"
    compare(f, c, fields | {"District": "Wrong"}, t, 409)
    preview = compare(f, c, fields, t)
    assert preview["summary"].endswith("30 units")
    d["source"] = preview["source"]
    row = write(f, base(f) + "records", **d)
    step(f, original, "archive")
    step(f, row, "submit", status=409)


def test_revision_calculation_and_hold(flow: Flow) -> None:
    f = flow
    c = "15-008"
    d = draft(f, c)
    d["fields"]["Target users"] = "100"
    authorize(f, c, propose(f, c))
    (original,) = lookup(f, c)
    before = compare(f, c, d["fields"], original)
    assert before["summary"].endswith("10 users")
    revision = send(
        f,
        policy_path(f, c),
        status=201,
        version=1,
        content=json.dumps({"Policy": "Trial", "Rollout percent": "25"}),
        reason="Change limit",
    )
    authorize(f, c, revision)
    compare(f, c, d["fields"], original, 409)
    (new,) = lookup(f, c)
    after = compare(f, c, d["fields"] | new["fields"], new)
    assert after["summary"].endswith("25 users")
    bad = send(
        f,
        policy_path(f, c),
        status=201,
        version=2,
        content='{"other":"25"}',
        reason="Wrong schema",
    )
    authorize(f, c, bad)
    assert not lookup(f, c)
    # A self-referral can be examined but cannot advance to a signed review.
    c = "12-017"
    authorize(f, c, propose(f, c))
    (t,) = lookup(f, c)
    data = draft(f, c)
    data["fields"]["Referred account"] = data["fields"]["Referrer ID"]
    held = compare(f, c, data["fields"], t)
    assert not held["allowed"]
    draft_row = write(f, base(f) + "records", **(data | {"source": held["source"]}))
    step(f, draft_row, "submit", status=409)
