from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_d10 import prepare
from test_d10_boundaries import change
from test_d10_boundaries import post as elevate
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import activate, cmd, handover, mine, owner, post, sale
from test_payments import get
from test_pos import bill, path, setup

from app.features.governance.models import Grant
from app.features.inventory.commands import now
from app.features.partners import periods, service


def url(f: Flow, kind: str = "policy") -> str:
    return f"outlets/{f.src}/settlement-" + kind


def init(f: Flow) -> None:
    prepare(f)
    elevate(
        f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10
    )
    with Session(f.engine) as db, db.begin():
        g = db.scalars(select(Grant).filter_by(outlet=f.src, role="warehouse")).one()
        g.role = "finance_officer"
        g.assigned = [g.role]


def policy(f: Flow, **rules: Any) -> None:
    u = url(f)
    p = send(
        f,
        u,
        action="propose",
        version=get(f, u)["version"],
        rules=rules,
        reason="Sandbox",
    )
    send(f, u, 0, 403, action="approve", revision=p["id"], reason="No")
    send(f, u, 1, action="approve", revision=p["id"], reason="Test")


def advance(monkeypatch: pytest.MonkeyPatch) -> None:
    end = now() + timedelta(days=40)
    monkeypatch.setattr(periods, "now", lambda: end)


def review(
    f: Flow, action: str, who: int, ref: str, status: int = 200, **data: Any
) -> Any:
    return send(
        f,
        url(f, "review"),
        who,
        status,
        **{"action": action, "reference": ref, "key": key(), "reason": "Proof", **data},
    )


def test_cash_and_dispute(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    shift = setup(f)
    activate(f, "franchise", rate=5)
    send(f, path(f) + "/receipts", **bill(shift))
    init(f)
    policy(f, escalate=40)
    fields: dict[str, Any] = {"owner": owner(f), "kind": "franchise"}
    cmd(f, "statement", status=409, **fields)
    advance(monkeypatch)
    r = cmd(f, "statement", **fields)
    assert r["snapshot"]["cycle"] == "monthly" and len(r["snapshot"]["lines"]) == 2
    cmd(f, "approve", 1, 409, request=r["id"])
    view = get(f, url(f, "review"), 3)
    ref = view["periods"][0]["reference"]
    data: dict[str, Any] = {"cash": 3200, "cod": 0, "remitted": 0}
    review(f, "reconcile", 3, ref, 409, **{**data, "cash": 100})
    k = key()
    review(f, "reconcile", 3, ref, key=k, **data)
    review(f, "reconcile", 3, ref, key=k, **data)
    review(f, "confirm", 3, ref, 403, **data)
    assert not review(f, "confirm", 0, ref, **data)["periods"]
    post(f, r)
    d = cmd(f, "dispute", 2, statement=r["id"], amount=50)["id"]
    cmd(f, "approve", 1, 403, request=d)
    assert Decimal(mine(f)["settlements"][0]["unresolved"]) == 50
    payout = cmd(f, "settle", owner=owner(f))
    assert Decimal(payout["amount"]) == 3040
    post(f, payout)
    review(f, "investigate", 3, d)
    review(f, "accept", 3, d, 403)
    review(f, "accept", 1, d, 403)
    review(f, "escalate", 1, d)
    review(f, "owner_accept", 1, d, 403)
    review(f, "owner_accept", 0, d)
    assert Decimal(mine(f)["settlements"][0]["net"]) == 3090
    assert Decimal(cmd(f, "settle", owner=owner(f))["amount"]) == 50


def test_agent(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    handover(f, sale(f, code))
    init(f)
    policy(f, dispute_days=3)
    assert Decimal(mine(f)["agreements"][0]["liability"]) == 80
    cmd(f, "withdraw", 2, 409, amount=10)
    advance(monkeypatch)
    row = post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    assert Decimal(mine(f)["available"]) == 80
    cmd(f, "adjust", status=409, statement=row["id"], kind="fee", amount=5)
    policy(f, fees=True, dispute_days=30)
    adj = cmd(f, "adjust", statement=row["id"], kind="fee", amount=5)
    cmd(f, "approve", 0, 403, request=adj["id"])
    post(f, adj)
    assert Decimal(mine(f)["available"]) == 75
    d = cmd(f, "dispute", 2, statement=row["id"], amount=10)["id"]
    review(f, "investigate", 3, d)
    review(f, "accept", 1, d)
    correction = post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    assert Decimal(correction["snapshot"]["opening"]) == 80
    assert Decimal(mine(f)["available"]) == 85
    post(f, cmd(f, "withdraw", 2, amount=85))
    assert Decimal(mine(f)["available"]) == 0
    future = now() + timedelta(days=4)
    monkeypatch.setattr(service, "now", lambda: future)
    cmd(f, "dispute", 2, 409, statement=row["id"], amount=5)


def test_owner_controls(flow: Flow) -> None:
    f = flow
    init(f)
    u = url(f)
    send(f, u, 1, 403, action="propose", version=0, rules={}, reason="Test")
    send(
        f,
        u,
        0,
        422,
        action="propose",
        version=0,
        rules={"dispute_days": 0},
        reason="Test",
    )
    policy(f)
    send(f, u, 0, 409, action="propose", version=0, rules={}, reason="Test")
    assert (
        f.c.get(f.path("settlement-review", 0), headers=f.headers(2)).status_code == 403
    )


def test_cod(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from test_d06 import apply, book, fixture, purchase
    from test_delivery_desk import move
    from test_pos import act

    f = flow
    addr = fixture(f)
    elevate(
        f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10
    )
    apply(f)
    policy(f)
    act(f, "configure", name="Store", active=True, version=0)
    act(f, "configure", device="T1", name="Front", active=True, version=0)
    shift = act(f, "open", 1, device="T1", opening="100")["id"]
    order = purchase(f, book(f, addr))
    move(f, order, 0, "assign", courier="C1", tracking="T")
    for i, action in enumerate(["pick", "pack", "dispatch"], 1):
        move(f, order, i, action)
    move(f, order, 4, "deliver", cash="3550", proof="Handover")
    move(f, order, 5, "settle_cod", 1, shift=shift, cash=3550)
    advance(monkeypatch)
    lines = get(f, url(f, "review"))["periods"]
    assert sum(Decimal(p["cod"]) for p in lines) == 3550
    assert sum(Decimal(p["remitted"]) for p in lines) == 3550
    assert sum(Decimal(p["cash"]) for p in lines) == 0


def test_split_disputes_and_linked_corrections(
    flow: Flow, monkeypatch: pytest.MonkeyPatch
) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    handover(f, sale(f, code))
    init(f)
    policy(f, escalate=40)
    advance(monkeypatch)
    s = post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    post(f, cmd(f, "adjust", statement=s["id"], kind="credit", amount=70))
    first = cmd(f, "dispute", 2, statement=s["id"], amount=25)["id"]
    second = cmd(f, "dispute", 2, statement=s["id"], amount=20)["id"]
    review(f, "investigate", 3, first)
    review(f, "accept", 1, first, 403)
    review(f, "escalate", 1, first)
    review(f, "owner_decline", 0, first)
    review(f, "investigate", 3, second)
    review(f, "accept", 1, second)
    correction = post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    cmd(f, "dispute", 2, 409, statement=correction["id"], amount=1)
