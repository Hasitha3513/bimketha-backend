from decimal import Decimal
from typing import Any

import pytest
from test_catalog import shop as shop  # noqa: PLC0414
from test_d08 import apply
from test_d10 import prepare
from test_d10_boundaries import change, post
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import cmd, mine, owner
from test_payments import get
from test_pos import act, bill, path, setup

ITEM = {"sku": "TEA1", "slug": "black", "units": 1}


def start(f: Flow) -> str:
    s = setup(f)
    prepare(f)
    apply(f, exchanges=True, store_credit=True)
    return s


def sale(f: Flow, s: str, **kw: Any) -> str:
    return str(
        send(f, path(f) + "/receipts", **bill(s, member=owner(f), **kw))["sale"]["id"]
    )


def request(
    f: Flow, s: str, r: str, n: int = 1, m: int = 0, status: int = 200, **kw: Any
) -> str:
    result = act(
        f,
        "exchange",
        0,
        status,
        shift=s,
        receipt=r,
        returns=[{**ITEM, "units": n}],
        replacements=[{**ITEM, "units": m}] if m else [],
        **{"restock": True, "sealed": True, **kw},
    )
    return str(result.get("id"))


def test_reserved_replacement(flow: Flow) -> None:
    f = flow
    s = start(f)
    r = sale(f, s)
    a = request(f, s, r, m=2)
    act(f, "approve", 0, 403, review=a)
    act(f, "approve", 1, review=a)
    assert f.free() == 5
    act(f, "post", 1, 409, review=a, reference="Proof", collected=1599)
    act(f, "post", 1, 422, review=a, collected=1600)
    assert f.free() == 5
    k = key()
    for _ in range(2):
        v = act(f, "post", 1, key=k, review=a, reference="Proof", collected=1600)
        assert v["review"]["estimate"]["issued"][0]["units"] == 2
    assert f.free() == 6
    act(f, "post", 1, 409, review=a, reference="Proof", collected=1600)
    act(f, "reverse", 0, 409, shift=s, receipt=r, restock=False)
    request(f, s, r, 2, status=409)
    assert Decimal(get(f, path(f))["shifts"][0]["expected"]) == 4900
    assert Decimal(mine(f)["points"]) == 16


def test_partial_and_credit(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime, timedelta

    from fastapi import HTTPException

    from app.features.finance import service as finance
    from app.features.pos import wallet

    f = flow
    s = start(f)
    r = sale(f, s)
    url = path(f) + "/credit"
    a = request(f, s, r, credit=True)
    act(f, "approve", 1, review=a)
    act(f, "post", 1, 403, review=a, reference="Proof")
    assert f.free() == 7
    assert get(f, url, 3)["offers"] == []
    assert get(f, url, 2)["offers"][0]["review"] == a
    send(f, url, 3, 404, action="consent", key=key(), review=a, amount=1600)
    send(f, url, 2, 409, action="consent", key=key(), review=a, amount=1500)
    send(f, url, 2, action="consent", key=key(), review=a, amount=1600)
    act(f, "post", 1, review=a, reference="Proof")
    assert Decimal(get(f, url, 2)["balance"]) == 1600
    permit = send(f, url, 2, action="permit", key=key(), amount=1600)["id"]
    payment = bill(
        s,
        1,
        member=owner(f),
        method="store_credit",
        credit_permit=permit,
        electronic=1600,
        cash=0,
    )
    charge = path(f) + "/receipts"
    send(f, charge, 0, 409, **{**payment, "electronic": 1500, "cash": 100})
    assert (
        send(f, "pos/receipts/sync", outlet=f.src, receipts=[payment])[0]["status"]
        == "rejected"
    )
    with monkeypatch.context() as patch:
        later = datetime.now(UTC) + timedelta(minutes=11)
        patch.setattr(wallet, "now", lambda: later)
        send(f, charge, 0, 409, **payment)

    def fail(*args: Any, **kwargs: Any) -> None:
        raise HTTPException(503)

    with monkeypatch.context() as patch:
        patch.setattr(finance, "till_sale", fail)
        send(f, charge, 0, 503, **payment)
    assert Decimal(get(f, url, 2)["balance"]) == 1600 and f.free() == 8
    redeemed = send(f, charge, **payment)["sale"]["id"]
    send(f, charge, 0, 409, **{**payment, "client_id": key()})
    assert Decimal(get(f, url, 2)["balance"]) == 0
    rev = act(f, "reverse", shift=s, receipt=redeemed, restock=False)["id"]
    act(f, "approve", 1, review=rev)
    act(f, "post", 1, review=rev, reference="Proof")
    assert Decimal(get(f, url, 2)["balance"]) == 1600


def test_reject_release_and_limits(flow: Flow) -> None:
    f = flow
    s = start(f)
    r = sale(f, s, electronic=400)
    a = request(f, s, r, m=1)
    act(f, "approve", 1, review=a)
    assert f.free() == 6
    act(f, "reject", 1, review=a)
    assert f.free() == 7
    apply(f, exchanges=True, branch=2000)
    a = request(f, s, r, restock=False)
    act(f, "approve", 1, review=a)
    act(f, "post", 1, review=a, reference="Proof")
    assert f.free() == 7
    assert Decimal(get(f, path(f))["shifts"][0]["expected"]) == 1500
    a = request(f, s, r)
    act(f, "approve", 1, 403, review=a)


def test_cumulative_rewards(flow: Flow) -> None:
    f = flow
    s = start(f)
    sale(f, s)
    post(f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10)
    rid = cmd(f, "redeem", 2, amount=20)["id"]
    cmd(f, "approve", 1, request=rid)
    r = sale(f, s, redemption=rid, points=20)
    assert Decimal(mine(f)["points"]) == 43
    for target in ("37.50", "32"):
        a = request(f, s, r)
        act(f, "approve", 1, review=a)
        act(f, "post", 1, review=a, reference="Proof")
        assert Decimal(mine(f)["points"]) == Decimal(target)
    request(f, s, r, status=409)


def test_other_item_and_expiry(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from datetime import UTC, datetime, timedelta

    from test_catalog import DRAFT, PACK
    from test_inventory import P

    from app.features.pos import exchanges

    f = flow
    s = setup(f)
    f.c.post(
        f.shop.product,
        json={
            **DRAFT,
            "version": 2,
            "packs": [PACK, {**PACK, "sku": "TEA2", "price": "1500"}],
        },
    ).raise_for_status()
    f.c.post(
        f.shop.product + "/publish", json={"reason": "Variant", "version": 3}
    ).raise_for_status()
    batch = f.post(
        P, "pack", order=f.order, sku="TEA2", units=1, code=key().replace("-", "")
    )
    f.post(P, "review", batch=batch)
    f.post(P, "release", who=1, batch=batch)
    prepare(f)
    apply(f, exchanges=True)
    r = sale(f, s)
    a = act(
        f,
        "exchange",
        receipt=r,
        shift=s,
        returns=[ITEM],
        replacements=[{**ITEM, "sku": "TEA2"}],
        restock=False,
    )["id"]
    act(f, "approve", 1, review=a)
    later = datetime.now(UTC) + timedelta(minutes=16)
    with monkeypatch.context() as patch:
        patch.setattr(exchanges, "now", lambda: later)
        act(f, "post", 1, 409, review=a, reference="Proof")
    result = act(f, "post", 1, review=a, reference="Proof")
    q = result["review"]["estimate"]
    assert q["issued"][0]["sku"] == "TEA2"
    assert Decimal(q["refund_cash"]) == 400


def test_concurrent_post_and_day_close(flow: Flow) -> None:
    from concurrent.futures import ThreadPoolExecutor

    f = flow
    s = start(f)
    r = sale(f, s)
    a = request(f, s, r, m=1)
    act(f, "approve", 1, review=a)
    nonce = key()

    def post_once(_: int) -> Any:
        return act(f, "post", 1, key=nonce, review=a, reference="Proof")

    with ThreadPoolExecutor(2) as pool:
        one, two = pool.map(post_once, range(2))
    assert one == two and f.free() == 7
    view = get(f, path(f))
    assert len(view["postings"]) == 3
    act(f, "close", shift=s, amount=3300, version=view["shifts"][0]["version"])
    day = act(f, "close_day", day=view["day"])["report"]
    assert Decimal(day["net_cash"]) == 3200 and Decimal(day["electronic"]) == 0
