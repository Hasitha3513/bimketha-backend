from datetime import timedelta
from decimal import Decimal
from typing import Any

import pytest
from test_catalog import shop as shop  # noqa: PLC0414
from test_d05 import advance, init
from test_d05 import policy as settle
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import activate, cmd, handover, mine, owner, post, reverse, sale
from test_payments import get

from app.features.inventory.commands import now
from app.features.partners import payouts, periods


def route(f: Flow, part: str = "policy") -> str:
    return f"outlets/{f.src}/payout-" + part


def policy(f: Flow, **kw: Any) -> None:
    u = route(f)
    row = send(
        f,
        u,
        action="propose",
        version=get(f, u)["version"],
        rules={"minimum": "10", "maximum": "50", **kw},
        reason="Sandbox",
    )
    send(f, u, 0, 403, action="approve", revision=row["id"], reason="Own")
    send(f, u, 1, action="approve", revision=row["id"], reason="Review")


def review(
    f: Flow, action: str, target: str, status: int = 200, who: int = 4, **kw: Any
) -> Any:
    return send(
        f,
        route(f, "review"),
        who,
        status,
        **{"key": key(), "action": action, "target": target, "reason": "Proof", **kw},
    )


def fixture(f: Flow) -> str:
    f.release()
    code = activate(f, "agent", rate=5)
    init(f)
    from sqlalchemy.orm import Session

    from app.features.governance.models import Grant
    from app.features.identity.models import Account, BrowserSession
    from app.features.identity.service import digest

    token = key()
    f.tokens.insert(3, token)
    with Session(f.engine) as db, db.begin():
        user = Account(name="Packing", email=key() + "@example.com")
        db.add(user)
        db.flush()
        expires = now() + timedelta(days=2)
        db.add_all(
            [
                BrowserSession(digest=digest(token), account=user.id, expires=expires),
                Grant(outlet=f.src, role="warehouse", account=user.id, expires=expires),
            ]
        )
    return code


def friday(monkeypatch: pytest.MonkeyPatch) -> None:
    days = 8 + (4 - periods.local(now() + timedelta(days=8)).weekday()) % 7
    monkeypatch.setattr(payouts, "now", lambda: now() + timedelta(days=days))


def start(f: Flow, monkeypatch: pytest.MonkeyPatch) -> str:
    code = fixture(f)
    policy(f)
    order = sale(f, code)
    handover(f, order)
    assert mine(f)["payout"]["earnings"][0]["status"] == "unverified payee"
    review(f, "verify_payee", owner(f), reference="PAYEE-TEST")
    assert mine(f)["payout"]["earnings"][0]["status"] == "clearing"
    cmd(f, "withdraw", 2, 409, amount=20)
    friday(monkeypatch)
    return order


def request(f: Flow, amount: int = 40) -> str:
    return str(cmd(f, "withdraw", 2, amount=amount)["id"])


def test_post_and_reversal(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    order = start(f, monkeypatch)
    assert Decimal(mine(f)["available"]) == 80
    cmd(f, "withdraw", 2, 409, amount=9)
    cmd(f, "withdraw", 2, 409, amount=51)
    r = request(f)
    cmd(f, "withdraw", 2, 409, amount=10)
    cmd(f, "approve", 1, 409, request=r)
    review(f, "finance_check", r, who=0)
    cmd(f, "approve", 0, 403, request=r)
    cmd(f, "approve", 1, request=r)
    cmd(f, "post", 1, 403, request=r)
    review(f, "record_transfer", r, 403, who=1, reference="BANK-001")
    token = key()
    for _ in range(2):
        review(f, "record_transfer", r, key=token, reference="BANK-001")
    assert Decimal(mine(f)["payout"]["requestable"]) == 10
    cmd(f, "withdraw", 2, 409, amount=11)
    reverse(f, order)
    state = mine(f)["payout"]
    assert Decimal(state["available"]) == -40 and state["adjustment_pending"]
    cmd(f, "statement", status=409, owner=owner(f), kind="agent")
    review(f, "review_reversal", state["earnings"][0]["entry"])
    assert not mine(f)["payout"]["adjustment_pending"]
    assert (
        Decimal(post(f, cmd(f, "statement", owner=owner(f), kind="agent"))["amount"])
        == -40
    )


def test_holds(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    order = start(f, monkeypatch)
    entry = mine(f)["payout"]["earnings"][0]["entry"]
    review(f, "hold", entry)
    assert Decimal(mine(f)["available"]) == 0
    review(f, "review_hold", entry)
    review(f, "release_hold", entry)
    r = request(f)
    review(f, "finance_check", r)
    cmd(f, "approve", 0, request=r)
    with monkeypatch.context() as m:
        stamp = payouts.now() + timedelta(days=1)
        m.setattr(payouts, "now", lambda: stamp)
        review(f, "record_transfer", r, 409, reference="BANK-X")
    send(f, f"orders/{order}/returns", key=key(), version=3, reason="Damaged")
    assert mine(f)["payout"]["earnings"][0]["status"] == "return hold"
    review(f, "record_transfer", r, 409, reference="BANK-X")


def test_policy_and_identity(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    start(f, monkeypatch)
    u = route(f)
    send(f, u, 1, 403, action="propose", version=1, rules={}, reason="Test")
    send(f, u, 0, 422, action="propose", version=1, rules={"maximum": 1}, reason="Test")
    send(f, u, 0, 409, action="propose", version=0, rules={}, reason="Test")
    r = request(f)
    review(f, "finance_check", r, 403, who=2)
    review(f, "finance_check", r)
    review(f, "revoke_payee", owner(f))
    review(f, "verify_payee", owner(f), reference="PAYEE-NEW")
    cmd(f, "approve", 0, 409, request=r)
    cmd(f, "reject", 0, request=r)
    r = request(f)
    policy(f, days=90)
    assert mine(f)["payout"]["earnings"][0]["status"] == "cleared"
    review(f, "finance_check", r, 409)
    cmd(f, "reject", 0, request=r)
    policy(f, enabled=False)
    cmd(f, "withdraw", 2, 409, amount=20)


def test_statement_and_dispute(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    start(f, monkeypatch)
    settle(f)
    cmd(f, "withdraw", 2, 409, amount=20)
    advance(monkeypatch)
    row = post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    assert Decimal(mine(f)["available"]) == 80
    cmd(f, "dispute", 2, amount=5, statement=row["id"])
    assert mine(f)["payout"]["earnings"][0]["status"] == "disputed"
    cmd(f, "withdraw", 2, 409, amount=10)


def test_concurrent_requests_and_weekly_reset(
    flow: Flow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from concurrent.futures import ThreadPoolExecutor

    f = flow
    start(f, monkeypatch)

    def reserve(_: int) -> int:
        return f.c.post(
            f.path("partners", 0),
            headers=f.headers(2),
            json={
                "key": key(),
                "action": "withdraw",
                "reason": "Request",
                "amount": 50,
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(reserve, range(2))) == [200, 409]
    row = next(r for r in mine(f)["requests"] if r["kind"] == "withdraw")
    ref = row["id"]
    review(f, "finance_check", ref)
    cmd(f, "approve", 0, request=ref)
    review(f, "record_transfer", ref, reference="BANK-1")
    assert Decimal(mine(f)["payout"]["requestable"]) == 0
    next_week = payouts.now() + timedelta(days=7)
    monkeypatch.setattr(payouts, "now", lambda: next_week)
    assert Decimal(mine(f)["payout"]["requestable"]) == 30
    ref = request(f, 30)
    review(f, "finance_check", ref)
    cmd(f, "approve", 0, request=ref)
    review(f, "record_transfer", ref, 409, reference="BANK-1")
    review(f, "record_transfer", ref, reference="BANK-2")
    assert Decimal(mine(f)["available"]) == 0
