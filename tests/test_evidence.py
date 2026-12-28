from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import send
from test_payments import get
from test_pos import act, setup
from test_records import base, draft, lookup, step, write
from test_stage_f import preview

from app.features.governance.models import Grant
from app.features.inventory.commands import today
from app.features.records.evidence import DOCUMENTS, LIVE, MASKED, RESTRICTED

Row = dict[str, Any]


def find(f: Flow, c: str, ref: str, who: int = 0, status: int = 200) -> Any:
    return send(
        f, base(f) + "workspaces/UX-" + c + "/evidence", who, status, reference=ref
    )


def sign(f: Flow, r: Row, status: int = 200) -> Any:
    return step(
        f,
        r,
        "review",
        1,
        status,
        decision="approve",
        verification={"summary": r["assessment"]["summary"], "evidence": r["evidence"]},
    )


def submit(f: Flow, data: Row) -> Any:
    return step(f, write(f, base(f) + "records", **data), "submit")


def entry(f: Flow, c: str, n: int = 1) -> Row:
    data = draft(
        f,
        c,
        {
            "Evidence ID": "REG-" + c,
            "Issuer": "Test desk",
            "Edition": str(n),
            "Effective": str(today()),
            "Expires": str(today() + timedelta(days=7)),
        },
    )
    for k in MASKED.intersection(data["fields"]):
        data["fields"][k] = "REF-TEST"
    data["evidence"] = "Issuer copy " + str(n)
    return data


def cases(f: Flow) -> list[Row]:
    refs = {"07-001": setup(f), "05-012": get(f, "auth/me", 2)["id"]}
    send(
        f, base(f) + "interests", 2, version=0, history=False, alerts=False, offers=True
    )
    result = []
    for c in sorted(set(DOCUMENTS) | set(LIVE) | set(RESTRICTED)):
        if c not in refs:
            doc = entry(f, c)
            assert sign(f, submit(f, doc))["state"] == "approved"
            refs[c] = doc["options"]["Evidence ID"]
        sources = find(f, c, refs[c])
        assert len(sources) == 1, c
        if c in DOCUMENTS:
            assert sources == lookup(f, c)
        data = draft(f, c, source=sources[0])
        data["evidence"] = "Independent check " + c
        result.append(data)
    return result


def test_scopes(flow: Flow) -> None:
    f = flow
    rows = cases(f)
    assert len(rows) == 30
    for data in rows:
        c = data["code"][3:]
        src = data["source"]
        for who in (1, 2, 3):
            find(f, c, src["id"], who, 403)
        assert not find(f, c, "MISSING")
        assert preview(f, data)["allowed"], c
        preview(f, data | {"source": src | {"version": "forged"}}, status=409)
        row = sign(f, submit(f, data))
        assert row["state"] == "approved" and not row["result"] and row["source"] == src
    shift = next(r for r in rows if r["code"] == "UX-07-001")
    act(f, "close", shift=shift["source"]["id"], amount=100, version=0)
    preview(f, shift, status=409)
    consent = rows[0]
    send(
        f,
        base(f) + "interests",
        2,
        version=1,
        history=False,
        alerts=False,
        offers=False,
    )
    preview(f, consent, status=409)


def test_versions(flow: Flow) -> None:
    f = flow
    for c in ("05-020", "15-010"):
        d = entry(f, c)
        ref = d["options"]["Evidence ID"]
        submitted = submit(f, d)
        assert not find(f, c, ref)
        sign(f, submitted)
        src = find(f, c, ref)[0]
        linked = draft(f, c, source=src)
        pending = submit(f, linked)
        sign(f, submit(f, d), 409)
        replacement = sign(f, submit(f, entry(f, c, 2)))
        assert find(f, c, ref)[0]["version"] != src["version"]
        sign(f, pending, 409)
        preview(f, linked, status=409)
        archived = step(f, replacement, "archive")
        assert not find(f, c, ref)
        step(f, archived, "restore", status=409)


def test_limits(flow: Flow) -> None:
    f = flow
    c = "05-020"
    doc = entry(f, c)
    ref = doc["options"]["Evidence ID"]
    path = base(f) + "records"
    for k, v in [
        ("Expires", str(today() - timedelta(days=1))),
        ("Effective", "2098-01-01"),
        ("Edition", "0"),
    ]:
        write(f, path, status=422, **(doc | {"options": doc["options"] | {k: v}}))
    write(
        f,
        path,
        status=422,
        **(doc | {"fields": doc["fields"] | {"Account number": "1234567890"}}),
    )
    get(f, base(f) + "workspaces/UX-" + c + "/sources", status=422)
    sign(f, submit(f, doc))
    src = find(f, c, ref)[0]
    data = draft(f, c, source=src)
    preview(f, data | {"fields": data["fields"] | {"Bank": "changed"}}, status=409)
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Grant)
            .where(Grant.outlet == f.src, Grant.role == "reviewer")
            .values(revoked=True)
        )
    assert not find(f, c, ref)
    write(f, path, status=409, **data)


def test_expiry(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    for c in ("07-010", "14-007"):
        doc = entry(f, c)
        sign(f, submit(f, doc))
        ref = doc["options"]["Evidence ID"]
        selected = find(f, c, ref)[0]
        data = draft(f, c, source=selected)
        saved = write(f, base(f) + "records", **data)
        with monkeypatch.context() as patch:
            patch.setattr(
                "app.features.records.evidence.today",
                lambda: today() + timedelta(days=8),
            )
            assert not find(f, c, ref)
            step(f, saved, "submit", status=409)
