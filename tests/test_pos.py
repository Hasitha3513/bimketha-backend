from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from fastapi import HTTPException
from sqlalchemy import delete, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_payments import get

from app.features.finance.models import TillEntry
from app.features.governance.models import Grant
from app.features.pos.models import Receipt


def path(f: Flow) -> str:
    return f"outlets/{f.src}/pos"


def act(f: Flow, action: str, who: int = 0, status: int = 200, **data: Any) -> Any:
    fields: dict[str, Any] = {"action": action, "reason": "Test", "key": key(), **data}
    return send(f, path(f), who, status, **fields)


def setup(f: Flow, who: int = 0) -> str:
    f.release()
    act(f, "configure", name="Store", active=True, version=0)
    act(f, "configure", device="T1", name="Front", active=True, version=0)
    nonce = key()
    a = act(f, "open", who, device="T1", opening="100", key=nonce)
    assert act(f, "open", who, device="T1", opening="100", key=nonce) == a
    act(f, "open", who, 409, device="T1", opening="100")
    return str(a["id"])


def bill(shift: str, units: int = 2, **data: Any) -> dict[str, Any]:
    return {
        "shift": shift,
        "client_id": key(),
        "device": "T1",
        "outlet_version": 1,
        "device_version": 1,
        "items": [{"slug": "black", "sku": "TEA1", "units": units, "price": "1600"}],
        "cash": "3200",
        **data,
    }


def sync(f: Flow, *items: dict[str, Any], who: int = 0) -> Any:
    return send(f, "pos/receipts/sync", who, outlet=f.src, receipts=items)


def test_split_reverse_close(flow: Flow) -> None:
    f = flow
    s = setup(f)
    sale = path(f) + "/receipts"
    b = bill(s, cash="3000", electronic="400")
    result = send(f, sale, **b)
    r = result["sale"]
    assert (
        r["total"] == "3200.00"
        and float(r["cash"]) == 2800
        and float(r["change"]) == 200
    )
    assert send(f, sale, **b)["status"] == "already_processed"
    assert f.free() == 7
    b["cash"] = "4000"
    send(f, sale, status=409, **b)
    state = get(f, path(f))
    assert float(state["shifts"][0]["expected"]) == 2900 and len(state["postings"]) == 2
    act(f, "close_day", status=409, day=state["day"])
    req = act(f, "reverse", shift=s, receipt=r["id"], restock=True)["id"]
    act(f, "approve", status=403, review=req)
    act(f, "post", 1, 409, review=req)
    act(f, "approve", 1, review=req)
    assert f.free() == 7
    k = key()
    for _ in range(2):
        assert act(f, "post", 1, review=req, key=k)["state"] == "posted"
    act(f, "reverse", status=409, shift=s, receipt=r["id"], restock=True)
    assert f.free() == 9
    entries = get(f, path(f))["postings"]
    assert len(entries) == 4 and {e["reversal_of"] for e in entries[2:]} == {
        e["id"] for e in entries[:2]
    }
    act(f, "cash_in", shift=s, amount=20, version=2)
    act(f, "cash_out", shift=s, amount=10, version=3)
    act(f, "close", status=409, shift=s, amount=110, version=3)
    act(f, "close", shift=s, amount=105, version=4)
    assert get(f, f"outlets/{f.src}/finance")["cases"][0]["kind"] == "pos_variance"
    close = act(f, "close_day", day=state["day"])["report"]
    assert (
        close["sales"] == close["refunds"] == "3200.00"
        and float(close["variance"]) == -5
    )
    act(f, "open", status=409, opening=0, device="T1")
    send(f, sale, status=409, **bill(s))
    assert sync(f, bill(s))[0]["reason"] == "shift_closed"
    for model in (Receipt, TillEntry):
        with Session(f.engine) as db, pytest.raises(DBAPIError):
            db.execute(delete(model).where(model.shift == UUID(s)))


def test_offline(flow: Flow) -> None:
    f = flow
    s = setup(f)
    valid = bill(s)

    def submit(_: int) -> Any:
        return sync(f, valid)[0]

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(submit, range(2))
    assert {a["status"], b["status"]} == {"accepted", "already_processed"}
    assert a["sale"]["id"] == b["sale"]["id"]
    invalid = bill(s, electronic="200")
    stale = bill(s)
    stale["items"][0]["price"] = "1"
    batch = sync(f, invalid, stale, bill(s, 8, cash="13000"), valid)
    assert [r.get("reason") for r in batch] == ["offline_limit", "price", "stock", None]
    assert sync(f, invalid)[0] == batch[0]
    assert f.free() == 7 and len(get(f, path(f))["receipts"]) == 1
    act(f, "close", status=409, shift=s, amount=3300, version=1)
    for entry in batch[:3]:
        act(f, "reject", 1, review=entry["review"])
    assert sync(f, invalid)[0]["status"] == "rejected"
    act(f, "close", shift=s, amount=3300, version=1)


def test_policy(flow: Flow) -> None:
    f = flow
    s = setup(f)
    act(f, "configure", status=409, device="T1", name="Front", active=True, version=1)
    act(f, "configure", device="T1", name="Front", active=False, version=1)
    sale = path(f) + "/receipts"
    send(f, sale, status=409, **bill(s))
    act(f, "configure", device="T1", name="Front", active=True, version=2)
    assert sync(f, bill(s))[0]["reason"] == "policy_changed"
    send(f, sale, 2, 403, **bill(s, device_version=3))
    send(f, sale, 3, 403, **bill(s, device_version=3))
    send(f, sale, status=409, **bill(s, device_version=3, cash="200"))
    send(f, sale, status=422, **bill(s, device_version=3, discount=10))
    assert send(f, sale, **bill(s, device_version=3))["status"] == "accepted"
    assert f.free() == 7


def test_partial(flow: Flow) -> None:
    f = flow
    s = setup(f)
    r = send(f, path(f) + "/receipts", **bill(s))["sale"]
    line = {"slug": "black", "sku": "TEA1", "units": 1}
    act(
        f,
        "partial",
        status=409,
        receipt=r["id"],
        returns=[{**line, "units": 2}],
        replacements=[line],
    )
    req = act(
        f,
        "partial",
        receipt=r["id"],
        returns=[line],
        replacements=[{**line, "units": 2}],
    )
    assert float(req["review"]["estimate"]["difference"]) == 1600
    act(f, "approve", status=403, review=req["id"])
    assert act(f, "approve", 1, review=req["id"])["state"] == "accepted_estimate"
    act(f, "post", 1, 409, review=req["id"])
    assert f.free() == 7 and len(get(f, path(f))["postings"]) == 1


def test_recover_stock(flow: Flow) -> None:
    f = flow
    s = setup(f)
    order = send(f, "orders", status=201, key=key(), quote_id=prepare(f))["id"]
    b = bill(s, 8, cash="12800")
    row = sync(f, b)[0]
    assert row["status"] == "review_required"
    act(f, "approve", 1, review=row["review"])
    act(f, "post", 1, 409, review=row["review"])
    send(f, "orders/" + order + "/cancel", key=key(), reason="changed")
    act(f, "post", 1, review=row["review"])
    assert sync(f, b)[0]["status"] == "already_processed" and f.free() == 1


def test_cashier_revoked(flow: Flow) -> None:
    f = flow
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Grant)
            .where(Grant.outlet == f.src, Grant.role == "warehouse")
            .values(role="cashier")
        )
    s = setup(f, 3)
    act(f, "configure", 3, 403, name="fake", active=True, version=1)
    send(f, path(f) + "/receipts", 0, 403, **bill(s))
    assert sync(f, bill(s), who=3)[0]["status"] == "accepted"
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Grant)
            .where(Grant.outlet == f.src, Grant.role == "cashier")
            .values(revoked=True)
        )
    assert sync(f, bill(s), who=3)[0]["reason"] == "unauthorized_shift"
    assert f.free() == 7


def test_atomic(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.features.finance import service

    f = flow
    s = setup(f)
    b = bill(s)

    def fail(*args: Any) -> None:
        raise HTTPException(503)

    with monkeypatch.context() as patch:
        patch.setattr(service, "till_sale", fail)
        send(f, path(f) + "/receipts", status=503, **b)
    assert f.free() == 9 and not get(f, path(f))["receipts"]
    assert send(f, path(f) + "/receipts", **b)["status"] == "accepted"


def test_changed_replay_and_late_shift(flow: Flow) -> None:
    f = flow
    s = setup(f)
    b = bill(s)
    assert sync(f, b)[0]["status"] == "accepted"
    b["cash"] = "3800"
    a = sync(f, b)[0]
    assert a["reason"] == "changed_replay" and sync(f, b)[0] == a
    act(f, "approve", 1, 409, review=a["review"])
    act(f, "reject", 1, review=a["review"])
    act(f, "close", shift=s, amount=3300, version=1)
    late = sync(f, bill(s))[0]
    act(f, "approve", 1, 409, review=late["review"])
    act(f, "reject", 1, review=late["review"])
    assert len(get(f, path(f))["receipts"]) == 1 and f.free() == 7


def test_recalled_reversal(flow: Flow) -> None:
    f = flow
    s = setup(f)
    r = send(f, path(f) + "/receipts", **bill(s))["sale"]
    req = act(f, "reverse", shift=s, receipt=r["id"], restock=True)["id"]
    act(f, "approve", 1, review=req)
    f.post("warehouse", "recall_source", order=f.order, who=1)
    act(f, "post", 1, 409, review=req)
    act(f, "reject", 1, review=req)
    req = act(f, "reverse", shift=s, receipt=r["id"], restock=False)["id"]
    act(f, "approve", 1, review=req)
    act(f, "post", 1, review=req)
    assert f.free() == 0 and len(get(f, path(f))["postings"]) == 2


def test_split_reference_and_limit(flow: Flow) -> None:
    from test_catalog import PACK

    f = flow
    s = setup(f)
    f.shop.release(version=2, packs=[{**PACK, "price": "600", "offers": []}])
    b = bill(s, cash="1000", electronic="400")
    b["items"][0]["price"] = "600"
    sale = send(f, path(f) + "/receipts", **b)["sale"]
    assert sale["total"] == "1200.00" and float(sale["change"]) == 200
    f.shop.release(version=4, packs=[{**PACK, "price": "25001", "offers": []}])
    high = bill(s, 1, cash="25001")
    high["items"][0]["price"] = "25001"
    assert sync(f, high)[0]["reason"] == "offline_limit"
    send(f, "pos/receipts/sync", status=422, outlet=f.src, receipts=[high] * 11)
    assert f.free() == 7


def test_terminal_scope(flow: Flow) -> None:
    f = flow
    s = setup(f)
    act(f, "configure", device="T2", name="Side", version=0, active=True)
    other = act(f, "open", device="T2", opening=0)["id"]
    b = bill(s)
    second = bill(other, device="T2", client_id=b["client_id"])
    assert [r["status"] for r in sync(f, b, second, b)] == [
        "accepted",
        "accepted",
        "already_processed",
    ]
    assert f.free() == 5
    get(f, path(f), 2, 403)
    act(f, "configure", name="Store", active=False, version=1)
    assert sync(f, bill(s))[0]["reason"] == "inactive_terminal"
