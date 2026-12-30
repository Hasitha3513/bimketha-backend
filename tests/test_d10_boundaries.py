from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_d10 import prepare
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_pos import act, bill, setup

from app.features.governance import boundaries
from app.features.governance.models import Grant


def post(f: Flow, path: str, who: int, status: int, **data: object) -> None:
    r = f.c.post(
        f.path(path, 0), headers=f.headers(who), json={"reason": "Test", **data}
    )
    assert r.status_code == status, r.text


def change(f: Flow, role: str) -> str:
    return (
        "staff/"
        + str(next(g["id"] for g in f.get("staff") if g["role"] == role))
        + "/boundaries"
    )


def assign(f: Flow, role: str, **scope: object) -> str:
    post(
        f,
        "staff",
        0,
        201,
        account=str(prepare(f)),
        role=role,
        scope=scope,
        expires=(datetime.now(UTC) + timedelta(hours=8)).isoformat(),
    )
    return change(f, role)


def test_owner_clock(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    prepare(f)
    url = change(f, "super_admin")

    def access() -> int:
        return f.c.get(f.path("finance", 0), headers=f.headers(1)).status_code

    assert access() == 403
    post(f, url, 1, 403, kind="elevation", version=0, minutes=1)
    post(f, url, 0, 422, kind="elevation", version=0, minutes=61)
    post(f, url, 0, 204, kind="elevation", version=0, minutes=1)
    assert access() == 200
    post(f, url, 0, 409, kind="elevation", version=0, minutes=1)

    class Later:
        fromisoformat = staticmethod(datetime.fromisoformat)

        @classmethod
        def now(cls, tz: object = None) -> datetime:
            return datetime.now(UTC) + timedelta(minutes=2)

    with monkeypatch.context() as m:
        m.setattr(boundaries, "datetime", Later)
        assert access() == 403
    post(f, url, 0, 204, kind="elevation", version=1, minutes=0)
    assert access() == 403


def test_register_limits(flow: Flow) -> None:
    f = flow
    s = setup(f)
    now = datetime.now(UTC)
    end = (now + timedelta(hours=4)).isoformat()
    url = assign(
        f, "branch_manager", start=(now + timedelta(hours=1)).isoformat(), end=end
    )
    assert f.c.get(f.path("pos", 0), headers=f.headers(2)).status_code == 403
    interval = {"start": (now - timedelta(hours=1)).isoformat(), "end": end}
    post(f, url, 0, 204, version=0, kind="scope", scope={**interval, "device": "T2"})
    assert not f.c.get(f.path("pos", 0), headers=f.headers(2)).json()["shifts"]
    act(f, "open", 2, 403, device="T1", opening="100")
    post(f, url, 0, 204, version=1, kind="scope", scope={**interval, "device": "T1"})

    def request(amount: str) -> str:
        return str(
            act(f, "discount", shift=s, amount=amount, items=bill(s, 1)["items"])["id"]
        )

    act(f, "approve", 2, review=request("160"))
    over = request("160.01")
    act(f, "approve", 2, 403, review=over)

    def profile() -> dict[str, object]:
        return next(
            dict(r) for r in f.get("roles")["roles"] if r["role"] == "branch_manager"
        )

    item = profile()
    limits = item["limits"]
    assert isinstance(limits, dict)
    limits["discount"] = "11"
    post(
        f,
        "roles/branch_manager/propose",
        0,
        204,
        permissions=item["permissions"],
        limits=limits,
        version=0,
    )
    act(f, "approve", 2, 403, review=over)
    post(f, "roles/branch_manager/approve", 1, 204, revision=profile()["revision"])
    act(f, "approve", 2, review=over)


def test_bin_scope(flow: Flow) -> None:
    f = flow
    batch = f.release()
    f.post("warehouse", "bin", code="B", capacity=1200)
    url = assign(f, "storekeeper", bins=["B"])

    def visible() -> bool:
        return bool(
            f.c.get(f.path("inventory", 0), headers=f.headers(2)).json()["stock"]
        )

    assert not visible()
    post(
        f,
        "inventory",
        2,
        403,
        action="count",
        key=str(uuid4()),
        batch=batch,
        version=0,
        counted=1,
    )
    post(f, url, 0, 422, version=0, kind="scope", scope={"bins": ["unknown"]})
    post(f, url, 0, 204, version=0, kind="scope", scope={"bins": ["A"]})
    assert visible()
    post(
        f,
        "warehouse/relocate",
        2,
        403,
        key=str(uuid4()),
        order=f.order,
        source_bin="A",
        destination_bin="B",
    )
    post(f, url, 0, 204, version=1, kind="scope", scope={"bins": ["A", "B"]})
    post(
        f,
        "warehouse/relocate",
        2,
        200,
        key=str(uuid4()),
        order=f.order,
        source_bin="A",
        destination_bin="B",
    )


def test_all_limit_categories(flow: Flow) -> None:
    f = flow
    who = prepare(f)
    with Session(f.engine) as db, db.begin():
        g = db.scalar(select(Grant).filter_by(outlet=f.dest, account=who))
        assert g
        cases: list[tuple[str, list[int | None]]] = [
            ("branch_manager", [10, 25000, 10000, 50000, 10000, 10000, 0]),
            ("supervisor", [5, 5000, 0, 0, 0, 0, 0]),
            ("inventory_manager", [0, 0, 0, 0, 0, 100000, 5000]),
            ("general_manager", [None, None, 50000, 250000, 50000, None, 25000]),
        ]
        for role, amounts in cases:
            g.role = role
            db.flush()
            for key, ceiling in zip(boundaries.KEYS, amounts, strict=True):
                if ceiling != 0:
                    boundaries.enforce(db, who, f.dest, key, Decimal(ceiling or 999999))
                if ceiling is not None:
                    with pytest.raises(HTTPException) as exc:
                        boundaries.enforce(
                            db, who, f.dest, key, Decimal(ceiling) + Decimal("0.01")
                        )
                    assert exc.value.status_code == 403


def test_worker_window_and_transfer_quote(flow: Flow) -> None:
    f = flow
    batch = f.release()
    who = prepare(f)
    transfer = f.post(
        "inventory",
        "transfer",
        batch=batch,
        units=1,
        destination=f.dest,
        quote="10000.01",
    )
    with Session(f.engine) as db, db.begin():
        g = db.scalar(select(Grant).filter_by(outlet=f.dest, account=who))
        assert g
        g.role = "branch_manager"
    f.post("inventory", "accept", who=2, status=403, allocation=transfer)
    now = datetime.now(UTC)
    post(
        f,
        "staff",
        0,
        201,
        account=str(who),
        role="packing_officer",
        scope={
            "start": (now - timedelta(hours=1)).isoformat(),
            "end": (now + timedelta(hours=1)).isoformat(),
        },
        expires=(now + timedelta(hours=5)).isoformat(),
    )
    post(
        f,
        "packaging/schedule",
        0,
        403,
        key=str(uuid4()),
        batch=batch,
        worker=str(who),
        day=str(now.date() + timedelta(days=2)),
        machine="M1",
        start_minute=60,
        end_minute=120,
        version=0,
    )
