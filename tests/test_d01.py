from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from test_catalog import shop as shop  # noqa: PLC0414
from test_d04 import fixture
from test_d04 import policy as payout
from test_d04 import review as control
from test_d05 import init
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import activate, cmd, handover, mine, owner, reverse, sale
from test_payments import get
from test_pos import act, bill, path, setup

from app.features.inventory.commands import now
from app.features.partners import bonuses, payouts


def url(f: Flow, part: str = "review") -> str:
    return f"outlets/{f.src}/bonus-" + part


def policy(f: Flow, **kw: Any) -> None:
    u = url(f, "policy")
    panel = get(f, u)
    data = {
        "action": "propose",
        "reason": "Test",
        "version": panel["version"],
        "rules": {"threshold": 1600, "fixed": 200, "cap": 100, **kw},
    }
    send(f, u, 1, 403, **data)
    r = send(f, u, **data)
    send(f, u, 0, 409, **data)
    args = {"action": "approve", "reason": "Review", "revision": r["id"]}
    send(f, u, 0, 403, **args)
    send(f, u, 1, **args)


def view(f: Flow) -> Any:
    return get(f, url(f))["accounts"][0]


def run(f: Flow, action: str, who: int = 4, status: int = 200, **kw: Any) -> Any:
    return send(
        f,
        url(f),
        who,
        status,
        **{"owner": owner(f), "key": key(), "action": action, "reason": "Test", **kw},
    )


def finish(f: Flow, finance: int = 4) -> None:
    target = view(f)["pending"]["id"]
    run(f, "approve", finance, 403, target=target)
    run(f, "post", finance, 403, target=target)
    run(f, "approve", 0, target=target)
    run(f, "post", 0, 403, target=target)
    run(f, "post", finance, target=target)
    run(f, "post", finance, 409, target=target)


def close(monkeypatch: pytest.MonkeyPatch) -> None:
    later = now() + timedelta(days=65)
    monkeypatch.setattr(bonuses, "now", lambda: later)
    monkeypatch.setattr(payouts, "now", lambda: now() + timedelta(days=65))


def test_month(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    code = fixture(f)
    get(f, url(f), 2, 403)
    policy(f)
    order = sale(f, code)
    assert not view(f)["months"]
    handover(f, order)
    entry = next(e for e in mine(f)["entries"] if e["kind"] == "commission")
    cmd(f, "bonus", status=409, commission=entry["id"], amount=5)
    m = view(f)["months"][0]
    assert Decimal(m["cleared"]) == 0 and Decimal(m["sales"]) == 1600
    fields = {"month": m["month"], "amount": 100}
    run(f, "review", 4, 409, **fields)
    close(monkeypatch)
    policy(f, threshold=5000)
    m = view(f)["months"][0]
    assert m["revision"] == 1 and m["overdue"] and m["due"].endswith("-15")
    run(f, "review", 0, 403, **fields)
    run(f, "review", 4, 409, month=m["month"], amount=200)
    nonce = key()
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: run(f, "review", key=nonce, **fields), range(2))
    assert a == b
    finish(f)
    assert Decimal(mine(f)["available"]) == 180
    run(f, "review", 4, 409, **fields)
    reverse(f, order)
    assert Decimal(mine(f)["available"]) == 0
    run(f, "review", month=m["month"], amount=-100)
    finish(f)
    assert Decimal(mine(f)["available"]) == 0
    assert Decimal(mine(f)["bonus_months"][0]["posted"]) == 0


def test_hold(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    code = fixture(f)
    policy(f)
    payout(f, maximum=300)
    order = sale(f, code)
    handover(f, order)
    control(f, "verify_payee", owner(f), reference="PAYEE-TEST")
    close(monkeypatch)
    entry = mine(f)["payout"]["earnings"][0]["entry"]
    m = view(f)["months"][0]
    run(f, "review", month=m["month"], amount=100)
    target = view(f)["pending"]["id"]
    run(f, "approve", 0, target=target)
    control(f, "hold", entry)
    assert view(f)["months"][0]["held"] == 1
    run(f, "post", 4, 409, target=target)
    run(f, "reject", 0, target=target)
    control(f, "release_hold", entry)
    run(f, "review", month=m["month"], amount=100)
    finish(f)
    assert Decimal(mine(f)["payout"]["requestable"]) == 180
    control(f, "hold", entry)
    assert Decimal(mine(f)["payout"]["requestable"]) == 0


def register(f: Flow) -> tuple[str, str]:
    shift = setup(f)
    code = activate(f, "agent", rate=5)
    act(f, "configure", active=True, name="Store", version=1, referrals=True)
    init(f)
    return shift, code


def test_register(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from test_d03 import policy as tax
    from test_d08 import apply
    from test_exchange import request

    f = flow
    s, code = register(f)
    policy(f, threshold=3000)
    tax(f)
    r = send(
        f,
        path(f) + "/receipts",
        **bill(
            s,
            outlet_version=2,
            agent=code,
            cash="3520",
            tax_total="3520",
            tax_version=1,
        ),
    )["sale"]
    close(monkeypatch)
    m = view(f)["months"][0]
    assert Decimal(m["sales"]) == 3200
    run(f, "review", 3, month=m["month"], amount=100)
    finish(f, 3)
    apply(f, exchanges=True)
    target = request(f, s, r["id"])
    assert view(f)["months"][0]["held"] == 1
    assert Decimal(mine(f)["available"]) == 0
    act(f, "approve", 1, review=target)
    act(f, "post", 1, review=target, reference="Proof")
    m = view(f)["months"][0]
    assert Decimal(m["sales"]) == 1600 and Decimal(m["adjustment"]) == -100


def test_statement_and_dispute(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from test_d05 import advance
    from test_d05 import policy as settle
    from test_partners import post

    f = flow
    code = fixture(f)
    policy(f)
    handover(f, sale(f, code))
    settle(f, dispute_days=30)
    advance(monkeypatch)
    close(monkeypatch)
    r = post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    m = view(f)["months"][0]
    run(f, "review", month=m["month"], amount=100)
    finish(f)
    assert Decimal(mine(f)["available"]) == 80
    post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    assert Decimal(mine(f)["available"]) == 180
    cmd(f, "dispute", 2, statement=r["id"], amount=5)
    assert view(f)["months"][0]["held"] == 1
    assert Decimal(mine(f)["available"]) == 80


def test_disabled(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    code = fixture(f)
    policy(f, enabled=False)
    handover(f, sale(f, code))
    assert not view(f)["months"]
    policy(f, days=90)
    handover(f, sale(f, code))
    close(monkeypatch)
    m = view(f)["months"][0]
    assert m["closed"] and Decimal(m["adjustment"]) == 0
    assert Decimal(m["sales"]) == 1600
    run(f, "review", 4, 409, month=m["month"], amount=100)
