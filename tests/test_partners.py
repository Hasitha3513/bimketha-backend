from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import delete, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import PACK
from test_catalog import shop as shop  # noqa: PLC0414
from test_delivery import pay, step
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_payments import get
from test_pos import act, bill, path, setup

from app.features.inventory.commands import today
from app.features.partners.models import Entry, Proposal


def route(f: Flow) -> str:
    return f"outlets/{f.src}/partners"


def mine(f: Flow, who: int = 2) -> Any:
    return get(f, "partners?outlet=" + f.src, who)


def cmd(f: Flow, action: str, who: int = 0, status: int = 200, **extras: Any) -> Any:
    data: dict[str, Any] = {
        "action": action,
        "reason": "Sandbox",
        "key": key(),
        **extras,
    }
    return send(f, route(f), who, status, **data)


def owner(f: Flow) -> str:
    return str(get(f, "auth/me", 2)["id"])


def post(f: Flow, row: Any) -> Any:
    id = row["id"]
    cmd(f, "approve", 1, request=id)
    k = key()
    result = cmd(f, "post", 1, request=id, key=k)
    assert cmd(f, "post", 1, request=id, key=k) == result
    return result


def terms(f: Flow, kind: str, **extra: Any) -> Any:
    fields: dict[str, Any] = {
        "kind": kind,
        "name": "Sample",
        "owner": owner(f),
        "starts": "2020-01-01",
        "ends": "2099-12-31",
        "version": 0,
        **extra,
    }
    return cmd(f, "agreement", **fields)


def activate(f: Flow, kind: str, **extra: Any) -> str:
    post(f, terms(f, kind, **extra))
    return str(next(a["id"] for a in mine(f)["agreements"] if a["kind"] == kind))


def sale(f: Flow, code: str) -> str:
    q = prepare(f, units=1)
    nonce = key()
    id = send(f, "orders", status=201, quote_id=q, key=nonce, ref=code)["id"]
    send(f, "orders", status=409, quote_id=q, key=nonce)
    pay(f, id)
    return str(id)


def handover(f: Flow, id: str) -> None:
    step(f, id, 0, "pick")
    step(f, id, 1, "pack")
    nonce = key()
    for _ in range(2):
        step(f, id, 2, "collect", proof="ticket", key=nonce)


def reverse(f: Flow, id: str) -> None:
    send(f, f"orders/{id}/returns", key=key(), version=3, reason="return")
    step(f, id, 4, "authorize", 1)
    step(f, id, 5, "receive", proof="seal")
    step(f, id, 6, "inspect", restock=True)
    step(f, id, 7, "approve", 1)
    k = key()
    for _ in range(2):
        step(f, id, 8, "post", 1, key=k)


def test_agent(flow: Flow) -> None:
    f = flow
    f.release()
    draft = terms(f, "agent", rate=5)
    cmd(f, "approve", 0, 403, request=draft["id"])
    cmd(f, "post", 1, 409, request=draft["id"])
    post(f, draft)
    code = mine(f)["agreements"][0]["id"]
    public = get(f, "storefronts/" + code)
    assert public["name"] == "Sample" and "owner" not in public and "rate" not in public
    get(f, route(f), 2, 403)
    assert not mine(f, 3)["agreements"]
    send(f, "orders", 2, 403, quote_id=prepare(f, who=2), key=key(), ref=code)
    id = sale(f, code)
    assert float(mine(f)["pending"]) == 80 and float(mine(f)["available"]) == 0
    activate(f, "agent", version=1, rate=10)
    handover(f, id)
    assert float(mine(f)["available"]) == 80 and float(mine(f, 0)["points"]) == 16
    draw = cmd(f, "withdraw", 2, amount="60")
    assert float(mine(f)["available"]) == 20
    cmd(f, "withdraw", 2, 409, amount=21)
    post(f, draw)
    assert float(mine(f)["available"]) == 20
    reverse(f, id)
    desk = mine(f)
    assert float(desk["available"]) == -60 and float(mine(f, 0)["points"]) == 0
    earned, paid, clawback = desk["entries"]
    assert clawback["reversal_of"] == earned["id"] and earned["revision"] == 1
    with Session(f.engine) as db, pytest.raises(DBAPIError):
        db.execute(delete(Entry).where(Entry.id == UUID(paid["id"])))
    post(f, terms(f, "agent", active=False, version=2))
    get(f, "storefronts/" + code, status=404)
    assert not mine(f)["agreements"]
    cmd(f, "withdraw", 2, 403, amount=1)


def test_reference(flow: Flow) -> None:
    f = flow
    f.release()
    f.shop.release(version=2, packs=[{**PACK, "price": "600", "offers": []}])
    code = activate(f, "agent", rate=5)
    basket = send(
        f, "cart/line", outlet=f.src, version=0, slug="black", sku="TEA1", units=2
    )
    q = send(f, "quotes", outlet=f.src, version=basket["version"], key=key())
    id = send(f, "orders", status=201, quote_id=q["id"], key=key(), ref=code)["id"]
    pay(f, id)
    handover(f, id)
    assert float(mine(f, 0)["points"]) == 12 and float(mine(f)["available"]) == 60
    assert float(mine(f)["points"]) == 0


def test_referral(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "referrer")
    send(f, "orders", 2, 403, key=key(), quote_id=prepare(f, who=2), ref=code)
    id = sale(f, code)
    handover(f, id)
    handover(f, sale(f, code))
    assert float(mine(f)["points"]) == 50
    path = f"outlets/{f.src}/membership"
    assert float(get(f, path, 2)["referral"]) == 50
    nonce = key()
    draw = cmd(f, "redeem", 2, amount=40, key=nonce)
    assert cmd(f, "redeem", 2, amount=40, key=nonce) == draw
    assert float(get(f, path, 2)["points"]) == 10
    cmd(f, "redeem", 2, 409, amount=11)
    cmd(f, "reject", 1, request=draw["id"])
    reverse(f, id)
    assert float(mine(f)["points"]) == 0
    assert float(get(f, path, 2)["referral"]) == 0


def test_statement(flow: Flow) -> None:
    f = flow
    s = setup(f)
    activate(f, "franchise", rate=5)
    receipt = send(f, path(f) + "/receipts", **bill(s))["sale"]
    r = cmd(f, "statement", owner=owner(f), kind="franchise")
    cmd(f, "approve", 0, 403, request=r["id"])
    approved = post(f, r)
    assert float(approved["amount"]) == 3040
    with Session(f.engine) as db, pytest.raises(DBAPIError):
        db.execute(
            update(Proposal).where(Proposal.id == UUID(r["id"])).values(amount=1)
        )
    cmd(f, "statement", status=409, owner=owner(f), kind="franchise")
    d = cmd(f, "dispute", 2, statement=r["id"], amount=50)
    post(f, d)
    assert float(mine(f)["settlements"][0]["net"]) == 3090
    cmd(f, "dispute", 2, 409, statement=r["id"], amount=111)
    assert next(x for x in mine(f)["requests"] if x["id"] == r["id"]) == approved
    reverse_id = act(f, "reverse", shift=s, receipt=receipt["id"], restock=True)["id"]
    act(f, "approve", 1, review=reverse_id)
    act(f, "post", 1, review=reverse_id)
    assert (
        float(cmd(f, "statement", owner=owner(f), kind="franchise")["amount"]) == -3040
    )
    assert len(mine(f)["entries"]) == 4


def test_trade(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from app.features.partners import trade

    f = flow
    activate(
        f, "trade", price=400, minimum=5, days=7, credit=3500, slug="black", sku="TEA1"
    )
    cmd(f, "commit", 2, 409, units=4, version=1)
    c = cmd(f, "commit", 2, units=8, version=1)
    cmd(f, "commit", 2, 409, units=5, version=1)
    post(f, c)
    before = mine(f)["credit"][0]
    assert float(before["remaining"]) == 300 and float(before["committed"]) == 3200
    inv = cmd(f, "invoice", commitment=c["id"])
    cmd(f, "invoice", status=409, commitment=c["id"])
    post(f, inv)
    credit = mine(f)["credit"][0]
    assert (
        float(credit["committed"]) == 0 and credit["remaining"] == before["remaining"]
    )
    p = cmd(f, "payment", invoice=inv["id"], amount=1000)
    cmd(f, "payment", status=409, invoice=inv["id"], amount=2300)
    assert float(mine(f)["credit"][0]["outstanding"]) == 3200
    post(f, p)
    monkeypatch.setattr(trade, "today", lambda: today() + timedelta(days=10))
    result = mine(f)["credit"][0]
    assert (
        float(result["outstanding"]) == 2200
        and float(result["remaining"]) == 1300
        and result["aging"][0]["days_overdue"] == 3
    )
    assert not mine(f, 3)["credit"]


def test_race(flow: Flow) -> None:
    f = flow
    activate(
        f, "trade", price=400, minimum=5, days=7, credit=2500, slug="black", sku="TEA1"
    )

    def attempt(_: int) -> int:
        return f.c.post(
            "/api/v1/" + route(f),
            headers=f.headers(2),
            json={
                "action": "commit",
                "key": key(),
                "reason": "buy",
                "units": 5,
                "version": 1,
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [200, 409]
    row = mine(f)["requests"][0]
    post(f, row)
    post(f, cmd(f, "cancel", commitment=row["id"]))
    assert float(mine(f)["credit"][0]["remaining"]) == 2500


def test_previews(flow: Flow) -> None:
    f = flow

    def preview(mode: str, base: int, rate: int = 5) -> Any:
        return cmd(
            f,
            "preview",
            mode=mode,
            base=base,
            rate=rate,
            threshold=1000,
            upper=10,
            bonus=100,
            starts="2020-01-01",
            ends="2099-12-31",
            as_of="2026-12-01",
        )

    row = preview("royalty", 1200)
    preview("royalty", 1200, 9)
    assert (
        float(row["amount"]) == 60 and float(preview("threshold", 900)["amount"]) == 0
    )
    assert float(preview("progressive", 1200)["amount"]) == 70
    assert float(preview("inclusive", 1050)["snapshot"]["net"]) == 1000
    assert float(preview("exclusive", 1000)["snapshot"]["total"]) == 1050
    assert float(preview("exempt", 1000)["amount"]) == 0
    cmd(f, "post", 1, 409, request=row["id"])
    assert (
        not get(f, route(f))["entries"]
        and not get(f, f"outlets/{f.src}/finance")["journals"]
    )


def test_handoff(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    buyer = get(f, "auth/me")["id"]
    request = cmd(f, "assist", 2, buyer=buyer, slug="black", sku="TEA1", units=2)
    post(f, request)
    assert not mine(f, 3)["requests"]
    quote = prepare(f)
    k = key()
    for _ in range(2):
        order = send(
            f,
            "orders",
            status=201,
            key=k,
            quote_id=quote,
            ref=code,
            assist=request["id"],
        )
    assert mine(f, 0)["requests"][0]["state"] == "used"
    send(
        f,
        "orders",
        status=409,
        key=key(),
        quote_id=prepare(f),
        ref=code,
        assist=request["id"],
    )
    assert f.free() == 7
    pay(f, order["id"])
    handover(f, order["id"])
    assert float(mine(f)["available"]) == 160


def test_refund_blocks_withdrawal(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    id = sale(f, code)
    handover(f, id)
    req = cmd(f, "withdraw", 2, amount=80)
    cmd(f, "approve", 1, request=req["id"])
    reverse(f, id)
    cmd(f, "post", 1, 409, request=req["id"])
    cmd(f, "reject", 1, request=req["id"])
    assert float(mine(f)["available"]) == 0


def test_stale_decisions(flow: Flow) -> None:
    f = flow
    s = setup(f)
    activate(f, "franchise", rate=5)
    send(f, path(f) + "/receipts", **bill(s))
    row = cmd(f, "statement", owner=owner(f), kind="franchise")
    cmd(f, "approve", 1, request=row["id"])
    send(f, path(f) + "/receipts", **bill(s))
    cmd(f, "post", 1, 409, request=row["id"])
    cmd(f, "reject", 1, request=row["id"])
    fresh = cmd(f, "statement", owner=owner(f), kind="franchise")
    assert float(post(f, fresh)["amount"]) == 6080
    post(f, terms(f, "franchise", version=1, active=False))
    assert mine(f)["agreements"] == []
    cmd(f, "dispute", 2, 403, statement=fresh["id"], amount=1)


def test_posting_failure(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi import HTTPException

    from app.features.partners import rewards

    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    id = sale(f, code)
    step(f, id, 0, "pick")
    step(f, id, 1, "pack")

    def fail(*args: Any) -> None:
        raise HTTPException(503)

    with monkeypatch.context() as patch:
        patch.setattr(rewards, "deliver", fail)
        step(f, id, 2, "collect", status=503, proof="test")
    assert not mine(f)["entries"] and get(f, "deliveries")[0]["stage"] == "ready"
    step(f, id, 2, "collect", proof="test")
    assert len(mine(f)["entries"]) == 1
