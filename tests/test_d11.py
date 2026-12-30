from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_d10 import prepare
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_pos import act, bill, path, setup, sync

from app.features.pos.models import Shift


def policy(f: Flow, version: int = 0, device: str | None = None, **rules: Any) -> None:
    rev = act(f, "propose_offline", rules=rules, version=version, device=device)["id"]
    act(f, "approve_offline", 1, revision=rev, device=device)


def test_independent_control(flow: Flow) -> None:
    f = flow
    s = setup(f)
    data: dict[str, Any] = {"version": 0, "rules": {"enabled": False}}
    act(f, "propose_offline", 0, 403, **data)
    assert not f.get("pos")["offline_policies"]
    prepare(f)
    act(f, "propose_offline", 1, 403, **data)
    for bad in [
        {"tickets": 0},
        {"tickets": 101},
        {"restricted_roles": ["alien"]},
        {"minutes": 0},
        {"receipt": 0},
        {"receipt": 100, "total": 99},
        {"cash_only": False},
    ]:
        act(f, "propose_offline", 0, 422, version=0, rules=bad)
    act(f, "propose_offline", 0, 404, device="other", **data)
    act(
        f,
        "propose_offline",
        0,
        422,
        until=(datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        **data,
    )
    nonce = key()
    rev = act(f, "propose_offline", key=nonce, **data)["id"]
    assert act(f, "propose_offline", key=nonce, **data)["id"] == rev
    act(f, "propose_offline", 0, 409, **data)
    act(f, "approve_offline", 0, 403, revision=rev)
    act(f, "approve_offline", 1, 409, device="T1", revision=rev)
    old = bill(s, 1)
    assert sync(f, old)[0]["status"] == "accepted"
    act(f, "approve_offline", 1, revision=rev)
    act(f, "approve_offline", 1, 409, revision=rev)
    policy(f, device="T1", enabled=True)
    assert sync(f, old)[0]["status"] == "already_processed"
    blocked = sync(f, bill(s, 1))[0]
    assert blocked["reason"] == "offline_disabled"
    act(f, "approve", 1, review=blocked["review"])
    act(f, "post", 1, 409, review=blocked["review"])
    assert send(f, path(f) + "/receipts", **bill(s, 1))["status"] == "accepted"
    assert f.free() == 7


def test_device_budget(flow: Flow) -> None:
    f = flow
    s = setup(f)
    prepare(f)
    policy(f, device="T1", receipt="1600", total="3200", tickets=5, earn=False)
    assert sync(f, bill(s))[0]["reason"] == "offline_limit"
    for extra in [
        {"method": "card"},
        {"member": key()},
        {"points": "1"},
        {"saving": "1"},
    ]:
        assert sync(f, bill(s, 1, **extra))[0]["reason"] == "offline_limit"
    first = bill(s, 1)
    assert sync(f, first)[0]["status"] == "accepted"
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda _: sync(f, bill(s, 1))[0]["status"], range(2)))
    assert sorted(results) == ["accepted", "review_required"]
    act(f, "renew_offline", shift=s)
    assert sync(f, bill(s, 1))[0]["reason"] == "offline_exposure"
    assert f.get("pos")["offline_windows"][0]["used"] == 2
    assert f.free() == 7


def test_deadline_and_receipt_count(flow: Flow) -> None:
    f = flow
    s = setup(f)
    prepare(f)
    policy(f, tickets=1, minutes=5)
    with Session(f.engine) as db, db.begin():
        db.get_one(Shift, UUID(s)).opened = datetime.now(UTC) - timedelta(minutes=6)
    assert sync(f, bill(s))[0]["reason"] == "offline_expired"
    act(f, "renew_offline", 1, 403, shift=s)
    act(f, "renew_offline", shift=s)
    assert [r["status"] for r in sync(f, bill(s), bill(s))] == [
        "accepted",
        "review_required",
    ]
    policy(f, version=1, tickets=2)
    assert sync(f, bill(s))[0]["status"] == "accepted"


def test_temporary_and_inherited(flow: Flow) -> None:
    f = flow
    setup(f)
    prepare(f)
    policy(f, receipt="2000")
    policy(f, device="T1", receipt="1800")
    assert float(f.get("pos")["offline_windows"][0]["rules"]["receipt"]) == 1800
    r = act(
        f,
        "propose_offline",
        device="T1",
        rules=None,
        version=1,
        until=(datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
    )
    act(f, "approve_offline", 1, device="T1", revision=r["id"])
    w = f.get("pos")["offline_windows"][0]
    assert float(w["rules"]["receipt"]) == 2000
    assert datetime.fromisoformat(w["expires"]) < datetime.now(UTC) + timedelta(
        minutes=11
    )


def test_role_and_earning(flow: Flow) -> None:
    from test_partners import owner

    f = flow
    s = setup(f)
    user = owner(f)
    prepare(f)
    policy(f, restricted_roles=["business_owner"])
    assert sync(f, bill(s))[0]["reason"] == "offline_disabled"
    policy(f, version=1, tickets=20)
    sale = bill(s, member=user)
    assert sync(f, sale)[0]["status"] == "accepted"
    assert sync(f, sale)[0]["status"] == "already_processed"
    assert float(send(f, path(f) + "/member", shift=s, member=user)["available"]) == 32
