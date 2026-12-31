from typing import Any

from test_catalog import shop as shop  # noqa: PLC0414
from test_d05 import init as roles
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import activate, cmd, mine, post
from test_payments import get


def policy(f: Flow, **settings: Any) -> None:
    u = f"outlets/{f.src}/wholesale-policy"
    v = get(f, u)["version"]
    data = {"version": v, "rules": settings, "action": "propose", "reason": "Sandbox"}
    send(f, u, 1, 403, **data)
    r = send(f, u, **data)
    send(f, u, 0, 409, **data)
    send(f, u, 0, 403, action="approve", revision=r["id"], reason="Test")
    send(f, u, 1, action="approve", revision=r["id"], reason="Test")


def start(f: Flow, **rules: Any) -> str:
    id = activate(
        f,
        "trade",
        price=400,
        minimum=5,
        days=30,
        credit=60000,
        slug="black",
        sku="TEA1",
    )
    roles(f)
    policy(f, **rules)
    return id


def desk(f: Flow) -> str:
    return f"outlets/{f.src}/wholesale-review"


def request(
    f: Flow,
    kind: str,
    target: str,
    amount: int,
    ref: str,
    who: int = 3,
    status: int = 200,
) -> Any:
    return send(
        f,
        desk(f),
        who,
        status,
        action=kind,
        target=target,
        amount=amount,
        evidence=ref,
        key=key(),
        reason="Evidence checked",
    )


def accept(f: Flow, r: Any, status: int = 200) -> Any:
    return send(
        f,
        desk(f),
        0,
        status,
        action="accept",
        request=r["id"],
        key=key(),
        reason="Owner check",
    )


def commit(f: Flow, status: int = 200, **kwargs: Any) -> Any:
    return cmd(f, "commit", 2, status, units=5, version=1, **kwargs)


def quote(f: Flow, offset: int = 0) -> str:
    from datetime import timedelta

    from app.features.inventory.commands import today

    return str(
        post(
            f,
            cmd(
                f,
                "quote",
                2,
                units=5,
                version=1,
                territory=f.src,
                expires=str(today() + timedelta(days=offset)),
            ),
        )["id"]
    )


def test_prepaid(flow: Flow) -> None:
    f = flow
    a = start(f)
    assert float(mine(f)["credit"][0]["limit"]) == 0
    commit(f, 409)
    request(f, "facility", a, 1000, "ref-1", status=409)
    q = quote(f)
    commit(f, 409, quote=q, prepaid=True)
    receipt = request(f, "prepay", q, 2000, "Cash-001")
    accept(f, receipt)
    c = post(f, commit(f, quote=q, prepaid=True))
    commit(f, 409, quote=q, prepaid=True)
    post(f, cmd(f, "invoice", commitment=c["id"]))
    assert float(mine(f)["credit"][0]["outstanding"]) == 0


def test_limit(flow: Flow) -> None:
    f = flow
    a = start(f, enabled=True)
    request(f, "facility", a, 55000, "Evidence", status=409)
    r = request(f, "facility", a, 3000, "Verified 1")
    cmd(f, "approve", 1, 403, request=r["id"])
    accept(f, r)
    c = post(f, commit(f))
    commit(f, 409)
    i = post(f, cmd(f, "invoice", commitment=c["id"]))
    post(f, cmd(f, "payment", invoice=i["id"], amount=1000))
    assert float(mine(f)["credit"][0]["remaining"]) == 2000
    commit(f)


def test_due_and_writeoff(flow: Flow, monkeypatch: Any) -> None:
    from datetime import timedelta

    from sqlalchemy.orm import Session

    from app.features.inventory.commands import today
    from app.features.partners import trade

    f = flow
    a = start(f, enabled=True, writeoffs=True, days=14)
    accept(f, request(f, "facility", a, 10000, "LIMIT-14"))
    c = post(f, commit(f))
    inv = post(f, cmd(f, "invoice", commitment=c["id"]))["id"]

    def day(offset: int) -> None:
        monkeypatch.setattr(trade, "today", lambda: today() + timedelta(days=offset))
        monkeypatch.setattr(
            "app.features.partners.wholesale.today",
            lambda: today() + timedelta(days=offset),
        )

    day(11)
    with Session(f.engine) as db, db.begin():
        assert trade.remind(db, f.src)
        db.flush()
        assert not trade.remind(db, f.src)
    assert mine(f)["credit"][0]["aging"][0]["notices"]
    day(14)
    assert mine(f)["credit"][0]["aging"][0]["reminder"] == "Due today"
    for lag, bucket in [(1, "1–30"), (31, "31–60"), (61, "61–90"), (91, "90+")]:
        day(14 + lag)
        account = get(f, desk(f), 3)[0]
        assert float(account["totals"][bucket]) == 2000
        assert account["blocked"]
        commit(f, 409)
    dispute = request(f, "writeoff", inv, 800, "Debt review 01")
    cmd(f, "payment", status=409, invoice=inv, amount=1300)
    accept(f, dispute)
    assert float(mine(f)["credit"][0]["outstanding"]) == 1200
    post(f, cmd(f, "payment", invoice=inv, amount=1200))
    assert not mine(f)["credit"][0]["blocked"]


def test_override(flow: Flow, monkeypatch: Any) -> None:
    from datetime import timedelta

    from app.features.inventory.commands import now
    from app.features.partners import trade

    f = flow
    a = start(f, enabled=True)
    accept(f, request(f, "facility", a, 1000, "File 01"))
    q = quote(f)
    request(f, "override", q, 2100, "Mismatch", status=409)
    req = request(f, "override", q, 2000, "Case 01")
    send(
        f,
        desk(f),
        3,
        403,
        action="accept",
        request=req["id"],
        key=key(),
        reason="Same maker",
    )
    accept(f, req)
    order = commit(f, quote=q)
    commit(f, 409, quote=q)
    monkeypatch.setattr(trade, "now", lambda: now() + timedelta(hours=25))
    cmd(f, "approve", 1, 409, request=order["id"])
    cmd(f, "reject", 1, request=order["id"])
    commit(f, 409, quote=q)


def test_partial_disabled(flow: Flow) -> None:
    f = flow
    a = start(f, enabled=True, partial=False)
    r = request(f, "facility", a, 4000, "Finance evidence")
    request(f, "facility", a, 3000, "finance evidence", status=409)
    accept(f, r)
    c = post(f, commit(f))
    inv = post(f, cmd(f, "invoice", commitment=c["id"]))["id"]
    cmd(f, "payment", status=409, invoice=inv, amount=1000)
    post(f, cmd(f, "payment", invoice=inv, amount=2000))
    assert float(mine(f)["credit"][0]["remaining"]) == 4000


def test_policy_change(flow: Flow) -> None:
    f = flow
    a = start(f, enabled=True)
    get(f, desk(f), 2, 403)
    request(f, "facility", a, 3000, "Manager", who=0, status=403)
    grant = request(f, "facility", a, 3000, "Sandbox proposal")
    policy(f, enabled=True, ceiling=2500)
    accept(f, grant, 409)
    accept(f, request(f, "facility", a, 2300, "Revised limit"))
    c = commit(f)
    policy(f)
    cmd(f, "approve", 1, 409, request=c["id"])
    cmd(f, "reject", 1, request=c["id"])
    commit(f, 409)


def test_concurrent_receipt(flow: Flow) -> None:
    from concurrent.futures import ThreadPoolExecutor

    f = flow
    start(f)
    q = quote(f)
    evidence = {
        "action": "prepay",
        "key": key(),
        "amount": "2000.00",
        "target": q,
        "reason": "Cash receipt",
        "evidence": "Till-400",
    }

    def submit(_: int) -> str:
        return str(send(f, desk(f), 3, 200, **evidence)["id"])

    with ThreadPoolExecutor(2) as pool:
        first, second = pool.map(submit, range(2))
    assert first == second
    send(f, desk(f), 3, 409, **{**evidence, "amount": "4000.00"})
    request(f, "prepay", q, 2000, "till-400", status=409)
    assert len(get(f, desk(f), 3)[0]["decisions"]) == 1


def test_late_prepaid(flow: Flow, monkeypatch: Any) -> None:
    from datetime import timedelta

    from app.features.inventory.commands import today
    from app.features.partners import trade

    f = flow
    a = start(f, enabled=True)
    accept(f, request(f, "facility", a, 6000, "Risk file 007"))
    first = post(f, commit(f))
    post(f, cmd(f, "invoice", commitment=first["id"]))
    q = quote(f)
    accept(f, request(f, "prepay", q, 2000, "Settlement 202"))
    monkeypatch.setattr(trade, "today", lambda: today() + timedelta(days=15))
    monkeypatch.setattr(
        "app.features.partners.wholesale.today", lambda: today() + timedelta(days=15)
    )
    commit(f, 409)
    # The receipt is tied to a valid quote.
    commit(f, 409, prepaid=True, quote=q)
    other = quote(f, 15)
    accept(f, request(f, "prepay", other, 2000, "Settlement 203"))
    order = post(f, commit(f, prepaid=True, quote=other))
    post(f, cmd(f, "invoice", commitment=order["id"]))
    account = mine(f)["credit"][0]
    assert len(account["aging"]) == 1 and float(account["outstanding"]) == 2000
    assert account["blocked"]


def test_account_review(flow: Flow) -> None:
    f = flow
    a = start(f, enabled=True)
    proposed = request(f, "facility", a, 4000, "File 1")
    accept(f, proposed)
    first = request(f, "facility", a, 5000, "File 2")
    second = request(f, "facility", a, 6000, "File 3")
    accept(f, first)
    accept(f, second, 409)
    assert float(mine(f)["credit"][0]["limit"]) == 5000
    send(
        f,
        desk(f),
        0,
        action="decline",
        request=second["id"],
        key=key(),
        reason="Stale risk assessment",
    )
    request(f, "facility", a, 4900, "file 1", status=409)


def test_duplicate_proposal(flow: Flow) -> None:
    from concurrent.futures import ThreadPoolExecutor

    f = flow
    a = start(f, enabled=True)
    accept(f, request(f, "facility", a, 2500, "File 22"))

    def attempt(_: int) -> int:
        return f.c.post(
            "/api/v1/" + f"outlets/{f.src}/partners",
            headers=f.headers(2),
            json={
                "action": "commit",
                "key": key(),
                "reason": "Order",
                "units": 5,
                "version": 1,
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(attempt, range(2))) == [200, 409]
    assert float(mine(f)["credit"][0]["committed"]) == 2000


def test_suspend(flow: Flow) -> None:
    f = flow
    a = start(f, enabled=True)
    accept(f, request(f, "facility", a, 5000, "Signed file 901"))
    order = post(f, commit(f))
    accept(f, request(f, "facility", a, 0, "Review file 902"))
    commit(f, 409)
    invoice = post(f, cmd(f, "invoice", commitment=order["id"]))
    post(f, cmd(f, "payment", invoice=invoice["id"], amount=2000))
    assert float(mine(f)["credit"][0]["outstanding"]) == 0
    commit(f, 409)
