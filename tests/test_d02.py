from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from test_catalog import shop as shop  # noqa: PLC0414
from test_d05 import advance, init
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_partners import activate, handover, mine, owner, reverse
from test_payments import get
from test_pos import act, bill, path, setup

from app.features.inventory.commands import now
from app.features.partners import periods, rewards


def fixture(f: Flow) -> str:
    shift = setup(f)
    activate(f, "franchise", rate=7)
    init(f)
    return shift


def url(f: Flow, part: str = "review") -> str:
    return f"outlets/{f.src}/royalty-" + part


def policy(f: Flow, **kw: Any) -> None:
    u = url(f, "policy")
    panel = get(f, u)
    a = panel["contract"]
    data = {
        "action": "propose",
        "reason": "Test",
        "version": panel["version"],
        "rules": {
            "agreement": a["id"],
            "agreement_version": a["version"],
            "signed_reference": "Sample",
            **kw,
        },
    }
    send(f, u, 1, 403, **data)
    r = send(f, u, **data)
    send(f, u, 0, 409, **data)
    args = {"action": "approve", "reason": "Review", "revision": r["id"]}
    send(f, u, 0, 403, **args)
    send(f, u, 1, **args)


def view(f: Flow) -> Any:
    return get(f, url(f), 3)["accounts"][0]


def run(f: Flow, action: str, who: int = 3, status: int = 200, **kw: Any) -> Any:
    return send(
        f,
        url(f),
        who,
        status,
        **{"owner": owner(f), "key": key(), "action": action, "reason": "Test", **kw},
    )


def finish(f: Flow) -> None:
    target = view(f)["pending"]["id"]
    run(f, "approve", 3, 403, target=target)
    run(f, "post", 3, 403, target=target)
    run(f, "approve", 0, target=target)
    run(f, "post", 0, 403, target=target)
    run(f, "post", target=target)
    run(f, "post", 3, 409, target=target)


def test_month(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    s = fixture(f)
    get(f, url(f), 2, 403)
    send(
        f,
        url(f, "policy"),
        0,
        409,
        action="propose",
        version=0,
        rules={},
        reason="Unsigned",
    )
    policy(f, threshold=2000, upper_rate=10)
    send(f, path(f) + "/receipts", **bill(s))
    assert not view(f)["preview"]
    advance(monkeypatch)
    p = view(f)["preview"]
    assert Decimal(p["amount"]) == 220 and p["due"].endswith("-10")
    fields = {"reference": "Test-1", "month": p["month"], "amount": 220}
    run(f, "statement", 0, 403, **fields)
    run(f, "statement", 3, 409, **{**fields, "amount": 5})
    nonce = key()
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: run(f, "statement", key=nonce, **fields), range(2))
    assert a == b
    finish(f)
    assert Decimal(mine(f)["royalty"]["balance"]) == 220
    assert not view(f)["preview"]
    run(f, "offset", 3, 409, amount=221, reference="Test")
    run(f, "offset", amount=20, reference="Credit")
    finish(f)
    run(f, "payment", amount=150, reference="Paid")
    finish(f)
    run(f, "payment", 3, 409, amount=10, reference="paid")
    assert Decimal(view(f)["balance"]) == 50


def test_late(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    s = fixture(f)
    policy(f)
    receipt = send(f, path(f) + "/receipts", **bill(s))["sale"]
    advance(monkeypatch)
    p = view(f)["preview"]
    run(f, "statement", month=p["month"], amount=160, reference="First")
    finish(f)
    policy(f, rate=12, offsets=False)
    run(f, "offset", 3, 409, amount=5, reference="Test")
    later = now() + timedelta(days=40)
    monkeypatch.setattr(rewards, "now", lambda: later)
    from test_d08 import apply
    from test_exchange import request

    apply(f, exchanges=True)
    target = request(f, s, receipt["id"])
    act(f, "approve", 1, review=target)
    act(f, "post", 1, review=target, reference="Proof")
    monkeypatch.setattr(periods, "now", lambda: later + timedelta(days=40))
    v = view(f)
    assert Decimal(v["overdue"]) == 160
    assert Decimal(v["preview"]["amount"]) == -80
    run(f, "statement", month=v["preview"]["month"], amount=-80, reference="Second")
    finish(f)
    assert Decimal(view(f)["balance"]) == 80


def test_web(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    from test_d10 import prepare as roles

    setup(f)
    activate(f, "franchise", rate=7)
    roles(f)
    policy(f)
    order = send(f, "orders", status=201, quote_id=prepare(f), key=key())["id"]
    payment = send(
        f, "payments", status=201, method="sandbox", order_id=order, key=key()
    )
    send(f, "payments/" + payment["id"] + "/simulate")
    advance(monkeypatch)
    assert not get(f, url(f))["accounts"][0]["preview"]
    handover(f, order)
    assert Decimal(get(f, url(f))["accounts"][0]["preview"]["amount"]) == 160
    reverse(f, order)
    assert Decimal(get(f, url(f))["accounts"][0]["preview"]["amount"]) == 0


def test_agreement_and_gate(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from test_d03 import policy as tax_policy
    from test_d05 import policy as reconcile
    from test_partners import post, terms

    f = flow
    s = fixture(f)
    policy(f, due_day=31)
    tax_policy(f)
    send(
        f,
        path(f) + "/receipts",
        **bill(s, tax_total="3520", tax_version=1, cash="3520"),
    )
    post(f, terms(f, "franchise", version=1, rate=3))
    send(
        f,
        path(f) + "/receipts",
        **bill(s, tax_total="3520", tax_version=1, cash="3520"),
    )
    advance(monkeypatch)
    v = view(f)["preview"]
    assert Decimal(v["turnover"]) == 3200
    assert Decimal(v["amount"]) == 160
    assert len(v["lines"]) == 1
    assert not any(e["kind"] == "royalty_preview" for e in mine(f)["entries"])
    reconcile(f)
    run(f, "statement", month=v["month"], amount=160, reference="Trial")
    target = view(f)["pending"]["id"]
    run(f, "approve", 0, 409, target=target)
    run(f, "reject", 0, target=target)
    assert not view(f)["pending"]


def test_replacement(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    from test_d08 import apply
    from test_exchange import request

    f = flow
    s = fixture(f)
    policy(f)
    receipt = send(f, path(f) + "/receipts", **bill(s))["sale"]
    policy(f, rate=10)
    apply(f, exchanges=True)
    target = request(f, s, receipt["id"], m=2)
    act(f, "approve", 1, review=target)
    act(f, "post", 1, review=target, reference="Proof", collected=1600)
    advance(monkeypatch)
    p = view(f)["preview"]
    assert Decimal(p["turnover"]) == 4800 and Decimal(p["amount"]) == 400
    assert [Decimal(x["fee"]) for x in p["lines"]] == [160, -80, 320]


def test_stale_offset(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    s = fixture(f)
    policy(f)
    send(f, path(f) + "/receipts", **bill(s))
    advance(monkeypatch)
    p = view(f)["preview"]
    run(f, "statement", month=p["month"], amount=160, reference="First")
    finish(f)
    run(f, "offset", amount=100, reference="Ref")
    target = view(f)["pending"]["id"]
    run(f, "approve", 0, target=target)
    policy(f, offsets=False)
    run(f, "post", 3, 409, target=target)
    run(f, "reject", 0, target=target)
    assert Decimal(view(f)["balance"]) == 160
