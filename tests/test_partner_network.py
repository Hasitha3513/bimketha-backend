from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import (
    activate,
    cmd,
    handover,
    mine,
    owner,
    post,
    reverse,
    route,
    sale,
    terms,
)
from test_payments import get
from test_pos import act, bill, path, setup

from app.features.inventory.commands import today


def apply(f: Flow, kind: str = "agent", version: int = 0) -> Any:
    return cmd(
        f,
        "apply",
        2,
        kind=kind,
        version=version,
        territory="North",
        name="Test",
        evidence=key(),
    )


def test_identity_renewal_and_moderation(flow: Flow) -> None:
    f = flow
    application = apply(f)
    cmd(f, "approve", 2, 403, request=application["id"])
    cmd(f, "approve", 1, request=application["id"])
    assert not mine(f)["agreements"]
    cmd(f, "post", 1, request=application["id"])
    assert not mine(f)["agreements"]
    agreement = terms(f, "agent", application=application["id"], rate=5)
    cmd(f, "approve", 1, request=agreement["id"])
    assert not mine(f)["agreements"]
    cmd(f, "post", 1, request=agreement["id"])
    a = mine(f)["agreements"][0]
    assert a["territory"] == "North"
    url = "storefronts/" + a["id"]
    get(f, url, status=404)
    store = cmd(f, "store", 2, partner=a["id"], name="New", visible=True)
    cmd(f, "approve", 1, request=store["id"])
    get(f, url, status=404)
    cmd(f, "post", 1, request=store["id"])
    assert get(f, url)["name"] == "New"
    cmd(f, "store", 2, 409, partner=a["id"], name="Stale", visible=False)
    renewed = post(f, apply(f, version=1))
    activate(f, "agent", version=1, application=renewed["id"])
    assert mine(f)["agreements"][0]["version"] == 2
    get(f, url, status=404)
    post(f, terms(f, "agent", active=False, version=2))
    cmd(f, "lead", 2, 403, buyer=owner(f), territory="North", due=str(today()))


def test_agent_pipeline_and_samples(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    buyer = get(f, "auth/me")["id"]
    fields = {"buyer": buyer, "due": str(today())}
    cmd(f, "lead", 2, 403, territory="Other", **fields)
    cmd(f, "lead", 2, 403, territory=f.src, buyer=owner(f), due=str(today()))
    lead = cmd(f, "lead", 2, territory=f.src, **fields)
    assert lead["snapshot"]["partner"] == code
    cmd(f, "lead", 2, 409, territory=f.src, **fields)
    cmd(f, "follow", 2, lead=lead["id"], stage="qualified", due=str(today()))
    pack = {"lead": lead["id"], "units": 2, "slug": "black", "sku": "TEA1"}
    cmd(f, "assist", 2, 409, buyer=get(f, "auth/me", 3)["id"], **pack)
    post(f, cmd(f, "assist", 2, buyer=buyer, **pack))
    sample = cmd(f, "sample", 2, **pack)
    cmd(f, "approve", 1, request=sample["id"])
    assert f.free() == 9
    cmd(f, "post", 1, request=sample["id"])
    assert f.free() == 7
    post(f, cmd(f, "sample_return", 2, sample=sample["id"]))
    cmd(f, "sample_return", 2, 409, sample=sample["id"])
    assert f.free() == 9
    assert not mine(f, 3)["requests"]


def test_clearing_and_clawback(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    order = sale(f, code)
    assert mine(f)["sales"][0]["partner"] == code and not mine(f, 3)["sales"]
    handover(f, order)
    commission = mine(f)["entries"][0]["id"]
    post(f, cmd(f, "bonus", commission=commission, amount=15))
    cmd(f, "bonus", status=409, commission=commission, amount=15)
    assert float(mine(f)["available"]) == 95
    statement = post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    assert float(statement["amount"]) == 95
    post(f, cmd(f, "withdraw", 2, amount=50))
    reverse(f, order)
    result = mine(f)
    assert (
        float(result["agreements"][0]["liability"]) == float(result["available"]) == -50
    )
    assert result["sales"][0]["state"] == "refunded"
    assert sum(bool(e["reversal_of"]) for e in result["entries"]) == 2
    corrections = post(f, cmd(f, "statement", owner=owner(f), kind="agent"))
    assert float(corrections["amount"]) == -145


def test_franchise_payment_and_reversal(flow: Flow) -> None:
    f = flow
    s = setup(f)
    activate(f, "franchise", rate=5)
    receipt = send(f, path(f) + "/receipts", **bill(s))["sale"]
    cmd(f, "settle", status=409, owner=owner(f))
    statement = post(f, cmd(f, "statement", owner=owner(f), kind="franchise"))
    post(f, cmd(f, "dispute", 2, statement=statement["id"], amount=50))
    payment = post(f, cmd(f, "settle", owner=owner(f)))
    assert float(payment["amount"]) == 3090
    cmd(f, "settle", status=409, owner=owner(f))
    assert float(mine(f)["agreements"][0]["liability"]) == 0
    ref = act(f, "reverse", shift=s, receipt=receipt["id"], restock=True)["id"]
    act(f, "approve", 1, review=ref)
    act(f, "post", 1, review=ref)
    assert float(mine(f)["agreements"][0]["liability"]) == -3090
    assert float(mine(f)["settlements"][0]["adjustment"]) == 0


def test_distributor_concurrency(flow: Flow) -> None:
    f = flow
    application = post(f, apply(f, "trade"))
    activate(
        f,
        "trade",
        application=application["id"],
        price=400,
        minimum=5,
        days=7,
        credit=3500,
        slug="black",
        sku="TEA1",
    )
    fields = {"units": 8, "version": 1}
    expires = str(today() + timedelta(days=4))
    cmd(f, "quote", 2, 403, territory="South", expires=expires, **fields)
    cmd(f, "commit", 2, 409, **fields)
    offers = [
        post(f, cmd(f, "quote", 2, territory="North", expires=expires, **fields))
        for _ in range(2)
    ]

    def place(q: Any) -> int:
        return f.c.post(
            "/api/v1/" + route(f),
            headers=f.headers(2),
            json={
                "action": "commit",
                "quote": q["id"],
                "reason": "Order",
                "key": key(),
                **fields,
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(place, offers)) == [200, 409]
    commitment = post(f, mine(f)["requests"][0])
    invoice = post(f, cmd(f, "invoice", commitment=commitment["id"]))
    post(f, cmd(f, "payment", invoice=invoice["id"], amount=1000))
    view = mine(f)["credit"][0]
    assert (
        float(view["aging"][0]["outstanding"]) == 2200
        and float(view["remaining"]) == 1300
    )
    post(f, cmd(f, "payment", invoice=invoice["id"], amount=2200))
    assert not mine(f)["credit"][0]["aging"]
    cmd(f, "commit", 2, 409, quote=commitment["parent"], **fields)


def test_expired_authority_and_outlet_ownership(flow: Flow, monkeypatch: Any) -> None:
    from app.features.partners import repository

    f = flow
    code = activate(f, "agent", rate=5, ends=str(today()))
    pending = cmd(f, "store", 2, partner=code, name="Profile", visible=True)
    cmd(f, "approve", 1, request=pending["id"])
    cmd(f, "store", 3, 404, partner=code, name="Wrong", visible=False)
    activate(f, "franchise", rate=5)
    cmd(
        f,
        "agreement",
        status=409,
        owner=get(f, "auth/me", 3)["id"],
        kind="franchise",
        name="Other",
        starts="2020-01-01",
        ends="2099-12-31",
        version=0,
    )
    monkeypatch.setattr(repository, "today", lambda: today() + timedelta(days=1))
    cmd(f, "post", 1, 409, request=pending["id"])
    get(f, "storefronts/" + code, status=404)
    cmd(
        f,
        "lead",
        2,
        403,
        buyer=get(f, "auth/me")["id"],
        territory=f.src,
        due=str(today()),
    )
    assert not mine(f)["sales"]


def test_expired_offer_and_stale_credit(flow: Flow, monkeypatch: Any) -> None:
    from app.features.partners import trade

    f = flow
    contract: dict[str, Any] = {
        "price": 400,
        "minimum": 5,
        "days": 7,
        "credit": 3500,
        "slug": "black",
        "sku": "TEA1",
    }
    activate(f, "trade", **contract)
    fields = {"units": 8, "version": 1}
    quote = post(f, cmd(f, "quote", 2, territory=f.src, expires=str(today()), **fields))
    monkeypatch.setattr(trade, "today", lambda: today() + timedelta(days=1))
    cmd(f, "commit", 2, 409, quote=quote["id"], **fields)
    c = cmd(f, "commit", 2, **fields)
    cmd(
        f,
        "agreement",
        status=409,
        kind="trade",
        name="Trade",
        owner=owner(f),
        starts="2020-01-01",
        ends="2099-12-31",
        version=1,
        **{**contract, "credit": 1000},
    )
    post(f, c)
    assert float(mine(f)["credit"][0]["remaining"]) == 300
