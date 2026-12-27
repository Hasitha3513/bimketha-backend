from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

import pytest
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import ADDRESS, PACK, cart, key, prepare, send
from test_payments import get
from test_pos import path, setup

from app.features.inventory.commands import now


def base(f: Flow) -> str:
    return f"outlets/{f.src}/delivery"


def option(
    f: Flow, kind: str, code: str, version: int = 0, enabled: bool = True, **kw: Any
) -> Any:
    return send(
        f,
        base(f) + "/options",
        kind=kind,
        code=code,
        name="Test " + code,
        key=key(),
        reason="Test",
        version=version,
        enabled=enabled,
        **kw,
    )


def quote(f: Flow, address: str, status: int = 200) -> Any:
    return send(
        f,
        "quotes",
        3,
        status,
        key=key(),
        outlet=f.src,
        version=cart(f, 3)["version"],
        address_id=address,
        selected={"zone": "Z1"},
    )


def move(
    f: Flow,
    order: str,
    version: int,
    action: str,
    who: int = 0,
    status: int = 200,
    **kw: Any,
) -> Any:
    return send(
        f,
        base(f) + "/" + order,
        who,
        status,
        **{
            "action": action,
            "version": version,
            "key": key(),
            "reason": "Fixture",
            **kw,
        },
    )


def test_delivery_cod(flow: Flow) -> None:
    f = flow
    shift = setup(f)
    driver = get(f, "auth/me", 2)["id"]
    send(
        f,
        f"outlets/{f.src}/staff",
        status=201,
        account=driver,
        role="driver",
        expires=(now() + timedelta(days=1)).isoformat(),
        reason="Driver",
    )
    addr = send(f, "addresses", 3, key=key(), **ADDRESS)["id"]
    zones = f"delivery-zones?outlet={f.src}&address_id={addr}"
    get(f, zones, 1, 404)
    option(f, "zone", "OTHER", location="Wrong", capacity=1, rate="1")
    option(f, "zone", "Z1", location="Test lane", capacity=1, rate="100")
    assert [z["code"] for z in get(f, zones, 3)["choices"]] == ["Z1"]
    send(
        f, "cart/line", 3, outlet=f.src, units=2, version=cart(f, 3)["version"], **PACK
    )
    stale = quote(f, addr)
    option(f, "zone", "Z1", 1, location="Test lane", capacity=1, rate="125")
    send(f, "orders", 3, 409, key=key(), quote_id=stale["id"])
    q = quote(f, addr)
    assert q["total"] == "3325.00"
    order = send(f, "orders", 3, 201, key=key(), quote_id=q["id"])["id"]
    assert not get(f, zones, 3)["choices"]
    quote(f, addr, 409)
    intent = send(f, "payments", 3, 201, key=key(), order_id=order, method="cod")
    assert get(f, "orders/" + order, 3)["state"] == "cod"
    assert get(f, base(f), 2) == []
    option(f, "courier", "fast", rate=50)
    move(f, order, 0, "assign", courier="fast", tracking="T1", driver=driver)
    move(f, order, 1, "pick")
    move(f, order, 1, "pack", status=409)
    move(f, order, 2, "pack")
    assert get(f, base(f), 2)[0]["driver"] == driver
    move(f, order, 3, "dispatch")
    move(f, order, 4, "deliver", status=403, proof="No", cash=3325)
    move(f, order, 4, "checkpoint", 2)
    move(f, order, 5, "fail", 2)
    assert get(f, "payments/" + intent["id"] + "/invoice", 3, 404)
    move(f, order, 6, "retry")
    move(f, order, 7, "deliver", 2, 409, proof="Short", cash=1)
    move(f, order, 7, "deliver", 2, proof="Signed", cash=3325)
    assert get(f, zones, 3)["choices"]
    assert (
        get(f, "payments/" + intent["id"] + "/invoice", 3)["snapshot"]["total"]
        == "3325.00"
    )
    move(f, order, 8, "settle_cod", status=409, shift=shift, cash=1)
    token = key()

    def settle(_: int) -> Any:
        return move(f, order, 8, "settle_cod", shift=shift, cash=3325, key=token)

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(settle, range(2))
    assert a == b
    move(f, order, 9, "settle_cod", status=409, shift=shift, cash=3325)
    assert get(f, path(f))["shifts"][0]["expected"] == "3425.00"
    send(f, "orders/" + order + "/returns", 3, key=key(), version=9, reason="Damaged")
    move(f, order, 10, "authorize", 1)
    move(f, order, 11, "receive", proof="Seal")
    move(f, order, 12, "inspect", restock=True)
    move(f, order, 13, "approve", 1)
    move(f, order, 14, "post", shift=shift)
    assert f.free() == 9
    till = get(f, path(f))
    assert till["shifts"][0]["expected"] == "100.00" and len(till["movements"]) == 2
    assert get(f, f"outlets/{f.src}/finance/statements")["totals"]["Assets"] == "0.00"


@pytest.mark.parametrize("prepaid", [False, True])
def test_uncollected(flow: Flow, prepaid: bool) -> None:
    f = flow
    f.release()
    order = send(f, "orders", 3, 201, key=key(), quote_id=prepare(f, 3))["id"]
    p = send(
        f,
        "payments",
        3,
        201,
        key=key(),
        order_id=order,
        method="sandbox" if prepaid else "cod",
    )
    if prepaid:
        send(f, "payments/" + p["id"] + "/simulate", 3)
    move(f, order, 0, "pick")
    move(f, order, 1, "pack")
    move(f, order, 2, "uncollected", proof="Sealed")
    move(f, order, 3, "inspect", restock=True)
    move(f, order, 4, "approve", 1)
    move(f, order, 5, "post", 1)
    assert f.free() == 9
    assert get(f, "orders/" + order, 3)["state"] == (
        "refunded" if prepaid else "cancelled"
    )
    assert len(get(f, f"outlets/{f.src}/finance")["journals"]) == (2 if prepaid else 0)


def test_failed_cod_no_phantom_receipt(flow: Flow) -> None:
    f = flow
    f.release()
    address = send(f, "addresses", 3, key=key(), **ADDRESS)["id"]
    order = send(
        f, "orders", 3, 201, key=key(), quote_id=prepare(f, 3, address_id=address)
    )["id"]
    token = key()
    intent = send(f, "payments", 3, 201, key=token, method="cod", order_id=order)
    assert intent == send(
        f, "payments", 3, 201, key=token, method="cod", order_id=order
    )
    send(
        f,
        f"outlets/{f.src}/payments/" + intent["id"] + "/review",
        status=409,
        action="approve",
        reason="Not prepaid",
    )
    option(f, "courier", "fast")
    move(f, order, 0, "assign", courier="fast", tracking="RTO")
    for v, action in enumerate(("pick", "pack", "dispatch", "fail"), 1):
        move(f, order, v, action)
    move(f, order, 5, "receive", proof="Return seal")
    move(f, order, 6, "inspect", restock=True)
    move(f, order, 7, "approve", 1)
    move(f, order, 8, "post", 1)
    assert f.free() == 9 and get(f, "payments", 3)[0]["state"] == "cancelled"
    get(f, "payments/" + intent["id"] + "/invoice", 3, 404)
    assert not get(f, f"outlets/{f.src}/finance")["journals"]


def test_site_limit_and_zone_disabled(flow: Flow) -> None:
    f = flow
    f.release()
    addr = send(f, "addresses", 3, key=key(), **ADDRESS)["id"]
    option(f, "zone", "Z1", location="Test", capacity=1, rate=50, enabled=False)
    assert get(f, f"delivery-zones?outlet={f.src}&address_id={addr}", 3) == {
        "configured": True,
        "choices": [],
    }
    send(
        f, "cart/line", 3, outlet=f.src, units=2, version=cart(f, 3)["version"], **PACK
    )
    quote(f, addr, 409)
    send(
        f,
        "quotes",
        3,
        409,
        key=key(),
        outlet=f.src,
        address_id=addr,
        version=cart(f, 3)["version"],
    )
    option(f, "link", f.dest)
    send(
        f,
        f"outlets/{f.dest}/delivery/options",
        2,
        kind="site",
        name="Test",
        code=f.src,
        capacity=1,
        location="North",
        key=key(),
        reason="Test",
        enabled=True,
        version=0,
    )
    q = prepare(f, 3, selected={"collection_site": f.dest})
    order = send(f, "orders", 3, 201, key=key(), quote_id=q)["id"]
    send(f, "payments", 3, 422, key=key(), order_id=order, method="cod")
    assert not get(f, "collection-sites?outlet=" + f.src, 3)
    send(f, "orders/" + order + "/cancel", 3, key=key(), reason="Change")
    assert len(get(f, "collection-sites?outlet=" + f.src, 3)) == 1
