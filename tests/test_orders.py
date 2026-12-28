from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from threading import Barrier
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414

from app.features.inventory.models import Allocation
from app.features.orders.models import Event, Order, Quote
from app.features.orders.service import expire_one

API = "/api/v1/"
PACK: dict[str, Any] = {"slug": "black", "sku": "TEA1"}
ADDRESS: dict[str, Any] = {
    "recipient": "Sample A",
    "phone": "0000000001",
    "address": "Test lane 1",
}


def key() -> str:
    return str(uuid4())


def send(f: Flow, path: str, who: int = 0, status: int = 200, **fields: Any) -> Any:
    r = f.c.post(API + path, json=fields, headers=f.headers(who))
    assert r.status_code == status, (path, r.text)
    return r.json()


def cart(f: Flow, who: int = 0) -> Any:
    return f.c.get(
        API + "cart", params={"outlet": f.src}, headers=f.headers(who)
    ).json()


def prepare(f: Flow, who: int = 0, units: int = 2, **extra: Any) -> str:
    basket = send(
        f,
        "cart/line",
        who,
        outlet=f.src,
        version=cart(f, who)["version"],
        units=units,
        **PACK,
    )
    q = send(
        f, "quotes", who, key=key(), outlet=f.src, version=basket["version"], **extra
    )
    assert q["total"] == f"{units * 1600}.00"
    return str(q["id"])


def test_guest_merge_and_saved_items(flow: Flow) -> None:
    f = flow
    payload: dict[str, Any] = {
        "outlet": f.src,
        "key": key(),
        "items": [{**PACK, "units": 2}],
    }
    send(f, "cart/line", outlet=f.src, version=0, units=1, **PACK)
    for _ in range(2):
        result = send(f, "cart/merge", **payload)
        assert result["items"] == [{**PACK, "units": 3}] and result["version"] == 2
    send(f, "cart/merge", status=409, **{**payload, "items": [{**PACK, "units": 1}]})
    send(f, "cart/line", status=409, outlet=f.src, version=1, units=0, **PACK)
    assert cart(f, 1)["items"] == []
    assert len(send(f, "saved", outlet=f.src, saved=True, **PACK)) == 1
    assert (
        f.c.get(API + "saved", params={"outlet": f.src}, headers=f.headers(1)).json()
        == []
    )
    assert send(f, "saved", outlet=f.src, saved=False, **PACK) == []
    send(
        f, "cart/line", status=422, outlet=f.src, version=2, units=2, price="1", **PACK
    )


def test_order_retry_history_and_cancellation(flow: Flow) -> None:
    f = flow
    f.release()
    address = send(f, "addresses", key=key(), **ADDRESS)
    quote = prepare(f, address_id=address["id"])
    attempt: dict[str, Any] = {"key": key(), "quote_id": quote}
    send(f, "orders", 1, 404, **attempt)
    order = send(f, "orders", status=201, **attempt)
    assert order == send(f, "orders", status=201, **attempt)
    send(f, "orders", status=409, key=key(), quote_id=quote)
    send(f, "orders", status=409, key=attempt["key"], quote_id=key())
    assert not cart(f)["items"] and f.free() == 7
    assert order["quote"]["address"]["recipient"] == "Sample A"
    path = "orders/" + order["id"]
    assert f.c.get(API + path, headers=f.headers(1)).status_code == 404
    assert f.c.get(API + "orders", headers=f.headers(0)).json() == [order]
    f.post("inventory", "consume", group=order["id"], status=404)
    cancel: dict[str, Any] = {"key": key(), "reason": "Changed plans"}
    send(f, path + "/cancel", 1, 404, **cancel)
    for _ in range(2):
        assert send(f, path + "/cancel", **cancel)["state"] == "cancelled"
    send(f, path + "/cancel", status=409, key=key(), reason="Again")
    assert f.free() == 9
    with Session(f.engine) as db:
        assert sorted(
            db.scalars(select(Event.state).where(Event.order_id == UUID(order["id"])))
        ) == ["cancelled", "pending"]


def test_last_pack(flow: Flow) -> None:
    f = flow
    f.release()
    f.post("inventory", "reserve", slug="black", sku="TEA1", units=8)
    quotes = [prepare(f, i, 1) for i in [0, 1]]

    def place(i: int) -> int:
        return f.c.post(
            API + "orders",
            json={"key": key(), "quote_id": quotes[i]},
            headers=f.headers(i),
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(place, [0, 1])) == [201, 409]
    assert f.free() == 0 and sum(len(cart(f, i)["items"]) for i in [0, 1]) == 1


@pytest.mark.parametrize("change", ["address", "withdraw", "cart", "expiry", "recall"])
def test_stale_quotes(flow: Flow, change: str) -> None:
    f = flow
    f.release()
    address = send(f, "addresses", key=key(), **ADDRESS)
    q = prepare(f, address_id=address["id"])
    if change == "address":
        path = API + "addresses/" + address["id"]
        for who, expected in [(1, 404), (0, 200), (0, 409)]:
            assert (
                f.c.patch(
                    path,
                    json={**ADDRESS, "version": 1, "recipient": "Other"},
                    headers=f.headers(who),
                ).status_code
                == expected
            )
    elif change == "withdraw":
        assert (
            f.c.post(
                f.shop.product + "/unpublish", json={"version": 2, "reason": "Test"}
            ).status_code
            == 200
        )
    elif change == "cart":
        send(f, "cart/line", version=1, outlet=f.src, units=3, **PACK)
    elif change == "expiry":
        with Session(f.engine) as db, db.begin():
            db.execute(
                update(Quote)
                .where(Quote.id == UUID(q))
                .values(expires=datetime.now(UTC) - timedelta(seconds=1))
            )
    else:
        f.post("warehouse", "recall_source", order=f.order, who=1)
    send(f, "orders", status=409, key=key(), quote_id=q)
    assert cart(f)["items"] and not f.get("inventory")["allocations"]


def test_expiry_once(flow: Flow) -> None:
    f = flow
    f.release()
    order = send(f, "orders", status=201, key=key(), quote_id=prepare(f))
    id = UUID(order["id"])
    past = datetime.now(UTC) - timedelta(seconds=2)
    with Session(f.engine) as db, db.begin():
        db.execute(update(Order).where(Order.id == id).values(expires=past))
        db.execute(
            update(Allocation).where(Allocation.group_id == id).values(expires=past)
        )
    assert f.free() == 9
    with Session(f.engine) as db, db.begin():
        assert expire_one(db)
        assert not expire_one(db)
    assert (
        f.c.get(API + "orders/" + str(id), headers=f.headers(0)).json()["state"]
        == "expired"
    )
    assert f.free() == 9
    assert (
        len([m for m in f.get("inventory")["movements"] if m["action"] == "expired"])
        == 1
    )


@pytest.mark.parametrize("workers", [2, 12])
def test_concurrent_retry(flow: Flow, workers: int) -> None:
    f = flow
    f.release()
    quote = prepare(f)
    nonce = key()
    ready = Barrier(workers, timeout=10)

    def submit(_: int) -> str:
        ready.wait()
        return str(send(f, "orders", status=201, key=nonce, quote_id=quote)["id"])

    with ThreadPoolExecutor(max_workers=workers) as pool:
        ids = set(pool.map(submit, range(workers)))
    assert len(ids) == 1
    assert f.free() == 7 and len(f.get("inventory")["allocations"]) == 1
    with Session(f.engine) as db:
        order = db.scalars(select(Order).filter_by(quote_id=UUID(quote))).one()
        assert str(order.id) in ids and order.key == UUID(nonce)
        assert (
            db.scalars(select(Event).filter_by(order_id=order.id)).one().state
            == "pending"
        )


def test_price_revision_and_immutable_history(flow: Flow) -> None:
    from test_catalog import DRAFT
    from test_catalog import PACK as ORIGINAL

    f = flow
    f.release()
    addr = send(f, "addresses", key=key(), **ADDRESS)
    quote = prepare(f, address_id=addr["id"])
    assert (
        f.c.post(
            f.shop.product,
            json={**DRAFT, "version": 2, "packs": [{**ORIGINAL, "price": "3000"}]},
        ).status_code
        == 200
    )
    assert (
        f.c.post(
            f.shop.product + "/publish", json={"version": 3, "reason": "Pricing"}
        ).status_code
        == 200
    )
    send(f, "orders", status=409, key=key(), quote_id=quote)
    payload: dict[str, Any] = {
        "key": key(),
        "outlet": f.src,
        "address_id": addr["id"],
        "version": 1,
    }
    fresh = send(f, "quotes", **payload)
    assert fresh == send(f, "quotes", **payload)
    assert fresh["total"] == "4800.00"
    order = send(f, "orders", status=201, key=key(), quote_id=fresh["id"])
    path = API + "addresses/" + addr["id"] + "?version=1"
    assert f.c.delete(path, headers=f.headers(1)).status_code == 404
    assert f.c.delete(path, headers=f.headers(0)).status_code == 204
    assert f.c.get(API + "addresses", headers=f.headers(0)).json() == []
    assert (
        f.c.get(API + "orders/" + order["id"], headers=f.headers(0)).json()["quote"]
        == fresh
    )


def test_checkout_failure_rolls_back(
    flow: Flow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import HTTPException

    from app.features.orders import service

    f = flow
    f.release()
    q = prepare(f)
    nonce = key()

    def fail(*args: Any) -> None:
        raise HTTPException(503)

    with monkeypatch.context() as patch:
        patch.setattr(service, "emit", fail)
        send(f, "orders", status=503, key=nonce, quote_id=q)
    assert f.free() == 9 and not f.get("inventory")["allocations"]
    assert cart(f)["items"] and not f.c.get(API + "orders", headers=f.headers(0)).json()
    send(f, "orders", status=201, key=nonce, quote_id=q)
    assert f.free() == 7
