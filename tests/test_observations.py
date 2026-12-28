"""Synthetic adapter events exercise the real signature and persistence boundary."""

import hmac
import json
import time
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from secrets import token_hex
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic import SecretStr
from sqlalchemy import delete, select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_evidence import sign, submit
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import API, send
from test_payments import get
from test_records import base, draft, step, write
from test_stage_f import preview

from app.features.governance.models import Grant
from app.features.inventory.commands import now, today
from app.features.records.models import Observation, WorkItem
from app.features.records.observations import READINGS

Row = dict[str, Any]


def event(f: Flow, c: str) -> Row:
    fields = draft(f, c)["fields"]
    fields.update(
        {
            "Bill": "BILL1",
            "Reference": "TEST1",
            "Printer": "PRINTER1",
            "Equipment": "SCALE1",
            "Humidity": "56",
            "Error rate": "2",
            "Latency": "150",
            "Failed jobs": "2",
            "Issued date": str(today()),
            "Last backup": str(today()),
        }
    )
    subject = next(
        (
            fields[k]
            for k in ("Bill", "Reference", "Printer", "Equipment")
            if k in READINGS[c]
        ),
        "SITE1",
    )
    return {
        "operation": str(uuid4()),
        "subject": subject,
        "event": str(uuid4()),
        "provider": "test1",
        "code": "UX-" + c,
        "outlet": f.src,
        "observed": now().isoformat(),
        "fields": {k: fields[k] for k in READINGS[c]},
    }


def configure(f: Flow) -> str:
    secret = token_hex(32)
    config = f.c.app.state.config  # type: ignore[attr-defined]
    config.observation_keys = {
        f"{f.src}/UX-{c}/test1": SecretStr(secret) for c in READINGS
    }
    return secret


def post(f: Flow, d: Row, secret: str, status: int = 200, age: int = 0) -> Any:
    data = json.dumps(d).encode()
    ts = str(int(time.time()) - age)
    sig = hmac.digest(secret.encode(), ts.encode() + b"." + data, "sha256").hex()
    res = f.c.post(
        API + "observations/callback",
        content=data,
        headers={
            "Content-Type": "application/json",
            "X-Timestamp": ts,
            "X-Signature": sig,
        },
    )
    assert res.status_code == status, res.text
    return res.json()


def find(f: Flow, d: Row, who: int = 0, status: int = 200) -> Any:
    return send(
        f,
        base(f) + "workspaces/" + d["code"] + "/observation",
        who,
        status,
        operation=d["operation"],
        subject=d["subject"],
    )


def cases(f: Flow, *, adapter: Callable[[Row], Row] | None = None) -> list[Row]:
    secret = configure(f)
    result = []
    for c in READINGS:
        d = event(f, c)
        assert find(f, d) == {"status": "missing", "source": None}
        late = event(f, c) | {"observed": (now() - timedelta(minutes=6)).isoformat()}
        assert post(f, late, secret)["status"] == "delayed"
        assert find(f, late) == {"status": "delayed", "source": None}
        receipt = adapter(d) if adapter else post(f, d, secret)
        assert receipt == post(f, d, secret) and receipt["status"] == "recorded"
        result.append(
            draft(
                f,
                c,
                {"Operation": d["operation"], "Subject": d["subject"]},
                find(f, d)["source"],
            )
        )
        if adapter:
            result[-1]["late"] = late["operation"]
    return result


def test_workflows(flow: Flow) -> None:
    f = flow
    rows = cases(f)
    assert len(rows) == 10
    for data in rows:
        assert preview(f, data)["allowed"], data
        approved = sign(f, submit(f, data))
        assert approved["state"] == "approved" and not approved["result"]
        write(f, base(f) + "records", status=409, **data)
        manual = sign(f, submit(f, draft(f, data["code"][3:])))
        assert not manual["source"] and not manual["result"]
    with Session(f.engine) as db:
        assert len(list(db.scalars(select(Observation).filter_by(outlet=f.src)))) == 20
        assert not db.scalar(select(WorkItem).filter_by(outlet=f.src))


def test_integrity(flow: Flow) -> None:
    f = flow
    secret = configure(f)
    c = "07-029"
    d = event(f, c)
    post(f, d, "bad", 401)
    post(f, d, secret, 401, age=601)
    for bad in ({"outlet": f.dest}, {"provider": "other"}):
        post(f, d | bad, secret, 401)
    for bad in (
        {"subject": "Other"},
        {"fields": d["fields"] | {"PIN": "bad"}},
        {"observed": (now() + timedelta(hours=1)).isoformat()},
    ):
        post(f, d | bad, secret, 422)
    for who in [1, 2, 3]:
        find(f, d, who, 403)
    with ThreadPoolExecutor(max_workers=3) as pool:
        receipts = list(pool.map(lambda _: post(f, d, secret), range(3)))
    assert receipts[0] == receipts[1] == receipts[2]
    for bad in (
        {"operation": str(uuid4())},
        {"event": str(uuid4())},
        {"fields": d["fields"] | {"Peripheral self-test": "Failed"}},
    ):
        post(f, d | bad, secret, 409)
    assert not find(f, d | {"subject": "Other"})["source"]
    src = find(f, d)["source"]
    data = draft(f, c, {"Operation": src["id"], "Subject": "Other"}, src)
    write(f, base(f) + "records", status=409, **data)
    preview(f, data | {"source": src | {"label": "Forged"}}, status=409)
    preview(f, data | {"fields": data["fields"] | {"Printer": "Wrong"}}, status=409)
    for stmt in (delete(Observation), update(Observation).values(subject="Other")):
        with pytest.raises(DBAPIError), Session(f.engine) as db, db.begin():
            db.execute(stmt.where(Observation.outlet == f.src))
    failed = event(f, c)
    failed["fields"]["Peripheral self-test"] = "Failed"
    post(f, failed, secret)
    bad_row = draft(
        f,
        c,
        {"Operation": failed["operation"], "Subject": failed["subject"]},
        find(f, failed)["source"],
    )
    assert not preview(f, bad_row)["allowed"]
    saved = write(f, base(f) + "records", **bad_row)
    step(f, saved, "submit", status=409)


def test_disabled_and_operation_scope(flow: Flow) -> None:
    f = flow
    d = event(f, "09-021")
    config = f.c.app.state.config  # type: ignore[attr-defined]
    config.observation_keys = {}
    post(f, d, token_hex(32), 503)
    secret = token_hex(32)
    config.observation_keys = {f"{f.src}/UX-09-021/test1": SecretStr(secret)}
    post(f, event(f, "09-022"), secret, 401)
    post(f, d | {"fields": d["fields"] | {"Humidity": "101"}}, secret, 422)
    post(f, d, secret)
    assert not find(f, d | {"code": "UX-09-022"})["source"]
    snap = find(f, d)["source"]
    data = draft(
        f, "09-021", {"Operation": d["operation"], "Subject": d["subject"]}, snap
    )
    data["key"] = str(uuid4())
    target = base(f) + "records"
    saved = write(f, target, **data)
    assert saved == write(f, target, **data)
    step(f, saved, "edit", status=409, **draft(f, "09-021"))
    assert get(f, f"outlets/{f.dest}/records", 2) == []


@pytest.mark.parametrize("change", ["revoked", "expired"])
def test_manager_access_rechecked(flow: Flow, change: str) -> None:
    secret = configure(flow)
    data = event(flow, "09-021")
    post(flow, data, secret)
    assert find(flow, data)["status"] == "recorded"
    find(flow, data, 2, 403)
    actor = get(flow, "auth/me")["id"]
    with Session(flow.engine) as db, db.begin():
        grant = db.scalars(
            select(Grant).filter_by(
                outlet=flow.src,
                role="manager",
                account=UUID(actor),
            )
        ).one()
        if change == "revoked":
            grant.revoked = True
        else:
            grant.expires = now() - timedelta(seconds=1)
    # Same authenticated session and same event. A grant is checked on every read.
    find(flow, data, status=403)
    assert get(flow, "auth/me")["id"] == actor
