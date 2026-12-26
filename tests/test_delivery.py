from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from fastapi import HTTPException
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import ADDRESS, key, prepare, send
from test_payments import get


def pay(f: Flow, order: str) -> str:
    p = send(f, "payments", status=201, key=key(), method="sandbox", order_id=order)
    assert send(f, "payments/" + p["id"] + "/simulate")["result"] == "paid"
    return str(p["id"])


def step(
    f: Flow, id: str, v: int, action: str, who: int = 3, status: int = 200, **extra: Any
) -> Any:
    path = f"outlets/{f.dest if who == 2 else f.src}/delivery/{id}"
    data: dict[str, Any] = {
        "key": key(),
        "action": action,
        "version": v,
        "reason": "test",
        **extra,
    }
    return send(f, path, who, status, **data)


def home(f: Flow) -> str:
    f.release()
    a = send(f, "addresses", key=key(), **ADDRESS)
    id = str(
        send(
            f, "orders", status=201, key=key(), quote_id=prepare(f, address_id=a["id"])
        )["id"]
    )
    pay(f, id)
    path = f"outlets/{f.src}/delivery/options"
    send(
        f,
        path,
        kind="courier",
        code="fast",
        name="Fast",
        rate="20",
        key=key(),
        enabled=True,
        version=0,
        reason="new",
    )
    step(f, id, 0, "assign", courier="fast", tracking="T1")
    send(
        f,
        path,
        kind="courier",
        code="fast",
        name="Fast",
        rate="40",
        key=key(),
        enabled=False,
        version=1,
        reason="retire",
    )
    step(f, id, 1, "assign", status=409, courier="fast", tracking="T2")
    step(f, id, 1, "pick", 0, 403)
    step(f, id, 1, "pick", 2, 404)
    step(f, id, 1, "pick")
    step(f, id, 2, "pack")
    step(f, id, 3, "dispatch")
    assert f.free() == 7
    return id


def test_route(flow: Flow) -> None:
    f = flow
    id = home(f)
    step(f, id, 4, "checkpoint", reason="Depot")
    step(f, id, 5, "checkpoint", reason="Door")
    step(f, id, 6, "deliver", status=422)
    step(f, id, 6, "deliver", proof="receipt-7")
    staff = get(f, f"outlets/{f.src}/delivery", 3)[0]
    assert staff["courier"]["rate"] == "20.00"
    assert staff["lots"] == [
        {"code": f.code, "sku": "TEA1", "units": 2, "state": "issued"}
    ]
    assert [e["reason"] for e in staff["events"] if e["action"] == "checkpoint"] == [
        "Depot",
        "Door",
    ]
    assert staff["events"][-1]["proof"] == "receipt-7"
    assert get(f, "deliveries", 1) == []
    customer = get(f, "deliveries")[0]
    assert customer["tracking"] == "T1" and customer["stage"] == "delivered"
    assert "receipt-7" not in str(customer)
    send(f, f"orders/{id}/returns", 1, 404, key=key(), version=7, reason="foreign")
    send(f, f"orders/{id}/returns", key=key(), version=7, reason="change")
    step(f, id, 8, "reject", 1)
    assert get(f, "deliveries")[0]["stage"] == "delivered"


def test_site(flow: Flow) -> None:
    f = flow
    f.release()
    q = prepare(f)
    nonce = key()
    send(f, "orders", status=409, key=nonce, quote_id=q, collection_site=f.dest)
    assert f.free() == 9
    send(
        f,
        f"outlets/{f.dest}/delivery/options",
        2,
        kind="site",
        code=f.src,
        name="Desk",
        key=key(),
        enabled=True,
        version=0,
        reason="open",
    )
    assert get(f, "collection-sites?outlet=" + f.src) == []
    send(f, "orders", status=409, key=nonce, quote_id=q, collection_site=f.dest)
    link = f"outlets/{f.src}/delivery/options"
    data: dict[str, Any] = {
        "key": key(),
        "kind": "link",
        "code": f.dest,
        "name": "Branch",
        "enabled": True,
        "version": 0,
        "reason": "permit",
    }
    send(f, link, 3, 403, **data)
    assert send(f, link, **data) == send(f, link, **data)
    data["enabled"] = False
    send(f, link, status=409, **data)
    data["key"] = key()
    send(f, link, status=409, **data)
    assert get(f, "collection-sites?outlet=" + f.src)[0]["outlet"] == f.dest
    id = send(f, "orders", status=201, key=nonce, quote_id=q, collection_site=f.dest)[
        "id"
    ]
    send(f, "orders", status=409, key=nonce, quote_id=q)
    step(f, id, 0, "pick", status=409)
    p = pay(f, id)
    step(f, id, 0, "pick")
    send(f, "payments/" + p + "/refunds", status=409, key=key(), reason="late")
    step(f, id, 1, "pack")
    step(f, id, 2, "collect", 3, 404, proof="test")
    assert get(f, f"outlets/{f.dest}/delivery", 2)[0]["stage"] == "ready"
    k = key()

    def collect(_: int) -> Any:
        return step(f, id, 2, "collect", 2, key=k, proof="test")

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(collect, range(2))
    assert a == b and a["stage"] == "delivered"
    step(f, id, 2, "collect", 2, 409, key=k, proof="changed")
    step(f, id, 3, "collect", 2, 409, proof="again")
    assert f.free() == 7
    assert (
        len([m for m in f.get("inventory")["movements"] if m["action"] == "collect"])
        == 1
    )


@pytest.mark.parametrize("restock", [True, False])
def test_return(flow: Flow, restock: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.features.finance import service

    f = flow
    id = home(f)
    step(f, id, 4, "deliver", proof="test")
    send(f, f"orders/{id}/returns", key=key(), version=5, reason="changed")
    step(f, id, 6, "authorize", 1)
    step(f, id, 7, "receive", proof="seal")
    step(f, id, 8, "inspect", restock=restock)
    step(f, id, 9, "post", 1, 409)
    step(f, id, 9, "approve", 1)
    assert f.free() == 7

    def fail(*args: Any) -> None:
        raise HTTPException(503)

    with monkeypatch.context() as patch:
        patch.setattr(service, "reverse", fail)
        step(f, id, 10, "post", 1, 503)
    assert f.free() == 7 and get(f, "deliveries")[0]["stage"] == "approved"
    k = key()
    for _ in range(2):
        assert step(f, id, 10, "post", 1, key=k)["stage"] == "refunded"
    assert f.free() == (9 if restock else 7)
    assert get(f, "orders/" + id)["state"] == "refunded"
    assert get(f, "payments")[0]["refund"]["state"] == "refunded"
    a, b = get(f, f"outlets/{f.src}/finance")["journals"]
    assert b["reversal_of"] == a["id"] and b["amount"] == a["amount"]


def test_failure(flow: Flow) -> None:
    f = flow
    id = home(f)
    step(f, id, 4, "fail")
    step(f, id, 5, "retry")
    step(f, id, 6, "fail")
    step(f, id, 7, "receive", proof="seal")
    step(f, id, 8, "retry", status=409)
    assert f.free() == 7
    step(f, id, 8, "inspect", restock=True)
    step(f, id, 9, "approve", 1)
    step(f, id, 10, "post", 1)
    assert f.free() == 9
    step(f, id, 11, "post", 1, 409)


def test_refund_blocks_pick(flow: Flow) -> None:
    f = flow
    f.release()
    id = send(f, "orders", status=201, key=key(), quote_id=prepare(f))["id"]
    p = pay(f, id)
    send(f, "payments/" + p + "/refunds", key=key(), reason="early")
    step(f, id, 0, "pick", status=409)


def test_recalled_before_handoff(flow: Flow) -> None:
    f = flow
    f.release()
    id = send(f, "orders", status=201, key=key(), quote_id=prepare(f))["id"]
    p = pay(f, id)
    step(f, id, 0, "pick")
    step(f, id, 1, "pack")
    f.post("warehouse", "recall_source", order=f.order, who=1)
    step(f, id, 2, "collect", status=409, proof="test")
    step(f, id, 2, "unpick", reason="recall")
    assert (
        send(f, "payments/" + p + "/refunds", key=key(), reason="recall")["state"]
        == "pending"
    )
    assert f.free() == 0


def test_independent_inspection(flow: Flow) -> None:
    f = flow
    f.release()
    id = send(f, "orders", 3, 201, key=key(), quote_id=prepare(f, who=3))["id"]
    p = send(f, "payments", 3, 201, key=key(), method="sandbox", order_id=id)
    send(f, "payments/" + p["id"] + "/simulate", 3)
    step(f, id, 0, "pick", 0)
    step(f, id, 1, "pack", 0)
    step(f, id, 2, "collect", 0, proof="ticket")
    send(f, f"orders/{id}/returns", 3, key=key(), version=3, reason="changed")
    step(f, id, 4, "authorize", 1)
    step(f, id, 5, "receive", 0, proof="seal")
    step(f, id, 6, "inspect", 0, restock=True)
    step(f, id, 7, "approve", 0, 403)
    step(f, id, 7, "approve", 1)
    f.post("warehouse", "recall_source", order=f.order, who=1)
    step(f, id, 8, "post", 1, 409)
    step(f, id, 8, "inspect", 0, restock=False)
    step(f, id, 9, "post", 1, 409)
    step(f, id, 9, "approve", 1)
    step(f, id, 10, "post", 1)
    assert get(f, "orders/" + id, 3)["state"] == "refunded"
