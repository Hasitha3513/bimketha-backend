from datetime import timedelta
from decimal import Decimal

import pytest
from test_catalog import shop as shop  # noqa: PLC0414
from test_d06 import apply, book, fixture, purchase
from test_d10 import prepare
from test_d10_boundaries import change, post
from test_delivery_desk import move
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_members import path as membership
from test_orders import key, send
from test_partners import cmd, mine, owner
from test_payments import get
from test_pos import act, bill, path, setup

from app.features.inventory.commands import now
from app.features.partners import loyalty


def url(f: Flow) -> str:
    return f"outlets/{f.src}/loyalty-policy"


def configure(f: Flow, **rules: object) -> None:
    u = url(f)
    p = send(
        f,
        u,
        action="propose",
        version=get(f, u)["version"],
        rules=rules,
        reason="Pilot",
        announcement="New earning rules",
    )["pending"]
    send(f, u, 0, 403, action="approve", revision=p["id"], reason="Pilot")
    send(f, u, 1, action="approve", revision=p["id"], reason="Review")


def test_terms(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    s = setup(f)
    prepare(f)
    configure(f, spend=20, value=2, silver=150)
    post(f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10)
    route = path(f) + "/receipts"
    m = owner(f)
    first = send(f, route, **bill(s, member=m))["sale"]
    assert mine(f)["loyalty"]["tier"] == "Silver"
    cmd(f, "redeem", 2, 409, amount=99)
    rid = cmd(f, "redeem", 2, amount=100)["id"]
    cmd(f, "approve", 1, request=rid)
    cmd(f, "post", 1, 409, request=rid)
    b = bill(s, member=m, points=100, redemption=rid, cash=3000)
    send(f, route, 0, 409, **b, loyalty_version=2)
    send(f, route, **b, loyalty_version=1)
    assert Decimal(mine(f)["points"]) == 210
    configure(f, months=2, spend=100)
    with monkeypatch.context() as patch:
        at = now()
        patch.setattr(loyalty, "now", lambda: at + timedelta(days=350))
        assert len(mine(f)["loyalty"]["notices"]) == 2
        patch.setattr(loyalty, "now", lambda: at + timedelta(days=370))
        assert Decimal(mine(f)["points"]) == 0
    req = act(f, "reverse", shift=s, receipt=first["id"], restock=True)["id"]
    act(f, "approve", 1, review=req)
    act(f, "post", 1, review=req)
    assert Decimal(mine(f)["points"]) == 50


def test_delivery(flow: Flow) -> None:
    f = flow
    addr = fixture(f)
    apply(f)
    configure(f, spend=100)
    order = purchase(f, book(f, addr))
    configure(f, online=False)
    move(f, order, 0, "assign", courier="C1", tracking="T")
    for i, action in enumerate(["pick", "pack", "dispatch"], 1):
        move(f, order, i, action)
    move(f, order, 4, "deliver", cash="3550", proof="Handover")
    assert Decimal(mine(f, 3)["points"]) == 32


def test_controls(flow: Flow) -> None:
    f = flow
    prepare(f)
    u = url(f)
    send(
        f,
        u,
        1,
        403,
        action="propose",
        version=0,
        rules={},
        reason="Test",
        announcement="Terms",
    )
    send(
        f,
        u,
        0,
        422,
        action="propose",
        version=0,
        rules={"silver": 1000},
        reason="Test",
        announcement="Terms",
    )
    configure(f, birthday="Special day")
    day = now().astimezone(loyalty.ZONE).strftime("%m-%d")
    send(f, membership(f), 2, action="birthday", month_day=day, key=key())
    assert get(f, membership(f), 2)["birthday_offer"] == "Special day"
    send(f, membership(f), 2, action="birthday", month_day=None, key=key())
    assert get(f, membership(f), 2)["birthday_offer"] is None
    send(
        f,
        u,
        0,
        409,
        action="propose",
        version=0,
        rules={},
        reason="Test",
        announcement="Terms",
    )
    p = send(
        f,
        u,
        action="propose",
        version=1,
        rules={},
        reason="Test",
        announcement="Later",
        starts=(now() + timedelta(days=3)).isoformat(),
    )
    send(f, u, 1, action="approve", revision=p["pending"]["id"], reason="Review")
    view = mine(f)["loyalty"]
    assert (
        view["active"]["version"] == 1
        and view["scheduled"][0]["announcement"] == "Later"
    )


def test_cap_and_clawback(flow: Flow) -> None:
    f = flow
    s = setup(f)
    prepare(f)
    configure(f, spend=20, value=4)
    post(f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10)
    route = path(f) + "/receipts"
    m = owner(f)
    first = send(f, route, **bill(s, member=m))["sale"]
    configure(f, pos=False, value=4)
    rid = cmd(f, "redeem", 2, amount=100)["id"]
    cmd(f, "approve", 1, request=rid)
    args = {"member": m, "points": 100, "redemption": rid, "loyalty_version": 2}
    send(f, route, 0, 409, **bill(s, units=1, cash=1200, **args))
    send(f, route, **bill(s, cash=2800, **args))
    req = act(f, "reverse", shift=s, receipt=first["id"], restock=True)["id"]
    act(f, "approve", 1, review=req)
    act(f, "post", 1, review=req)
    entry = mine(f)["loyalty"]["review"]
    assert entry and Decimal(mine(f)["points"]) == -100
    assert get(f, url(f))["debts"][0]["entry"] == entry
    configure(f, spend=10)
    send(f, route, **bill(s, member=m))
    cmd(f, "redeem", 2, 409, amount=100)
    send(f, url(f), 1, 403, action="review_balance", entry=entry, reason="Read")
    send(f, url(f), action="review_balance", entry=entry, reason="Reconciled")
    assert Decimal(mine(f)["points"]) == 220
    cmd(f, "redeem", 2, amount=100)


def test_offline(flow: Flow) -> None:
    from test_pos import sync

    f = flow
    s = setup(f)
    prepare(f)
    configure(f, offline=False)
    m = owner(f)
    assert sync(f, bill(s, member=m))[0]["status"] == "accepted"
    assert Decimal(mine(f)["points"]) == 0
    configure(f, offline=True)
    b = bill(s, member=m)
    assert sync(f, b)[0]["status"] == "accepted"
    assert sync(f, b)[0]["status"] == "already_processed"
    assert Decimal(mine(f)["points"]) == 32
