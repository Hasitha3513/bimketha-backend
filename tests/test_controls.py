from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import NAME
from test_catalog import shop as shop  # noqa: PLC0414
from test_delivery import pay
from test_engagement import cmd
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import PACK, cart, key, send
from test_partners import activate, handover, owner, reverse
from test_payments import get
from test_pos import act, bill, path, setup, sync

from app.features.operations.models import Journal
from app.features.partners.models import Agreement, Entry


def endpoint(f: Flow) -> str:
    return f"outlets/{f.src}/controls"


def run(f: Flow, action: str, who: int = 0, status: int = 200, **values: Any) -> Any:
    payload = {"action": action, "key": key(), "reason": "Synthetic", **values}
    return send(f, endpoint(f), who, status, **payload)


def step(
    f: Flow, row: Any, action: str, who: int = 1, status: int = 200, **data: Any
) -> Any:
    return run(f, action, who, status, target=row["id"], version=row["version"], **data)


def staff(f: Flow) -> Any:
    return get(f, endpoint(f) + "?staff=true")


def test_shelf(flow: Flow) -> None:
    f = flow
    f.release()
    items = get(f, "shelf?outlet=" + f.src)["items"]
    assert items[0]["title"] == NAME and items[0]["price"] == "1600.00"
    assert get(f, "shelf?outlet=" + f.dest)["items"] == []


@pytest.mark.parametrize("offline", [True, False])
def test_pos_estimates(flow: Flow, offline: bool) -> None:
    f = flow
    shift = setup(f)
    code = activate(f, "agent", rate=5)
    url = path(f) + "/receipts"
    send(f, url, status=409, **bill(shift, agent=code))
    act(f, "configure", active=True, name="Store", version=1, referrals=True)
    b = bill(shift, agent=code, outlet_version=2)
    send(f, url, status=403, buyer=owner(f), **b)
    r = sync(f, b)[0] if offline else send(f, url, **b)
    assert r["sale"]["estimate"] == "160.00"
    assert sync(f, b)[0]["status"] == "already_processed"
    req = act(f, "reverse", shift=shift, receipt=r["sale"]["id"], restock=True)["id"]
    act(f, "approve", 1, review=req)
    assert act(f, "post", 1, review=req)["review"]["estimate"]["reversal"] == "-160.00"
    with Session(f.engine) as db, db.begin():
        assert not db.scalar(
            select(Entry).where(Entry.outlet == f.src, Entry.kind == "commission")
        )
        db.get_one(Agreement, UUID(code)).active = False
    assert (
        sync(f, bill(shift, agent=code, outlet_version=2))[0]["status"]
        == "review_required"
    )


def test_float(flow: Flow) -> None:
    f = flow
    get(f, endpoint(f) + "?staff=true", 2, 403)
    run(f, "fund", 2, 403, reference="O", amount=500)
    row = run(f, "fund", reference="O", amount=500)
    step(f, row, "approve", 0, 403)
    assert staff(f)["available"] == "0"
    step(f, step(f, row, "approve"), "post")

    def reserve(ref: str) -> int:
        return f.c.post(
            "/api/v1/" + endpoint(f),
            headers=f.headers(0),
            json={
                "action": "spend",
                "key": key(),
                "reference": ref,
                "amount": 300,
                "reason": "test",
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(reserve, ["A", "B"])) == [200, 409]
    desk = staff(f)
    assert desk["available"] == "200.00"
    r = desk["cases"][-1]
    run(f, "spend", status=409, reference=r["reference"], amount=1)
    approval = step(f, r, "approve")
    k = key()
    assert step(f, approval, "post", key=k) == step(f, approval, "post", key=k)
    step(f, approval, "post", status=409)
    assert staff(f)["available"] == "200.00"
    step(f, run(f, "spend", reference="C", amount=200), "reject")
    assert staff(f)["available"] == "200.00"


def test_samples(flow: Flow) -> None:
    f = flow
    f.release()
    activate(f, "agent", rate=5)
    r = run(f, "sample", 2, units=2, **PACK)
    step(f, r, "post", status=409)
    approved = step(f, r, "approve")
    assert f.free() == 9
    issued = step(f, approved, "post")
    assert issued["details"]["lots"][0]["units"] == 2 and f.free() == 7
    step(f, issued, "return")
    step(f, issued, "return", status=409)
    assert f.free() == 9


def test_spotlight(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    url = f"storefronts/{code}/spotlight"
    r = run(f, "spotlight", 2, **PACK)
    step(f, r, "reject")
    assert get(f, url) == {}
    next_row = step(f, run(f, "spotlight", 2, **PACK), "approve")
    assert get(f, url) == {}
    stale = step(f, run(f, "spotlight", 2, **PACK), "approve")
    step(f, next_row, "post")
    step(f, stale, "post", status=409)
    step(f, next_row, "post", status=409)
    step(f, run(f, "spotlight", 2, **PACK), "reject")
    assert get(f, url) == PACK


def test_checkpoint(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    a = {"locale": "si", "compact": True}
    b = {"locale": "ta", "compact": False}
    ref = run(f, "settings", version=0, values=a)["details"]["checkpoint"]
    run(f, "settings", version=1, values=b)
    run(f, "restore", status=409, version=2, values=b, checkpoint=ref)
    run(f, "restore", status=409, version=1, values=a, checkpoint=ref)
    run(f, "settings", 2, version=0, values=b)
    run(f, "restore", 2, 409, version=1, values=a, checkpoint=ref)

    def interrupt(*args: Any) -> None:
        raise RuntimeError("interrupted")

    with monkeypatch.context() as m:
        m.setattr("app.features.operations.service.record", interrupt)
        with pytest.raises(RuntimeError, match="interrupted"):
            run(f, "restore", version=2, values=a, checkpoint=ref)
    assert get(f, endpoint(f))["cases"][0]["details"]["values"] == b
    run(f, "restore", version=2, values=a, checkpoint=ref)
    assert run(f, "undo", version=3)["details"]["values"] == b
    run(f, "undo", status=409, version=4)
    assert not staff(f)["cases"]


def test_legacy(flow: Flow) -> None:
    f = flow
    activate(f, "agent", rate=5)

    def scan() -> Any:
        return get(f, endpoint(f), 2)["issues"]

    a = run(f, "lead", 2, name="Test", due="2026-05-01", reference="A")
    b = run(f, "lead", 2, name=" TEST ", due="2026-05-01", reference="B")
    assert scan() == {b["id"]: "Duplicate lead"}
    for status in (200, 409):
        step(f, b, "merge", 2, status, into=a["id"], into_version=1)
    assert not scan()
    c = run(f, "lead", 2, name="", due="broken", reference="C")
    step(f, c, "correct", 2, 422, name="Other", due="2026-02-31")
    step(f, c, "correct", 2, name="Other", due="2026-02-28")
    doc = run(f, "document", 2, name="Sample", reference="D", link=key())
    assert scan() == {doc["id"]: "Broken agreement"}
    step(f, doc, "archive", 2)
    assert not scan()
    step(f, a, "dismiss", 2)
    step(f, a, "dismiss", 2, 409)
    assert not get(f, endpoint(f), 3)["cases"]
    with Session(f.engine) as db:
        assert any(
            j.payload.get("name") == " TEST "
            for j in db.scalars(select(Journal).where(Journal.outlet == f.src))
        )


def launch(f: Flow, **values: Any) -> Any:
    data = {
        "category": "tea",
        "product": "black",
        "code": "TEA",
        "starts": "2020-01-01",
        "ends": "2099-01-01",
        "discount": 1000,
        "minimum": 3000,
        **values,
    }
    return run(f, "campaign", **data)


def quote(f: Flow, units: int = 2, who: int = 0, status: int = 200) -> Any:
    line = send(
        f,
        "cart/line",
        who,
        outlet=f.src,
        units=units,
        version=cart(f, who)["version"],
        **PACK,
    )
    return send(
        f,
        "quotes",
        who,
        status,
        outlet=f.src,
        coupon="tea",
        version=line["version"],
        key=key(),
    )


def test_campaign(flow: Flow) -> None:
    f = flow
    f.release()
    launch(f, discount=100)
    launch(f, code="OTHER", product=None, status=409)
    quote(f, status=409)
    run(f, "stop", code="TEA")
    launch(f, code="NEXT", product=None)
    run(
        f,
        "campaign",
        2,
        403,
        **{k: v for k, v in staff(f)["cases"][-1]["details"].items() if k != "reason"},
    )


def test_coupon(flow: Flow) -> None:
    f = flow
    f.release()
    launch(f)
    quote(f, 1, status=409)
    q = quote(f)
    assert q["saving"] == "200.00" and q["total"] == "3000.00"
    k = key()
    order = send(f, "orders", status=201, key=k, quote_id=q["id"])
    assert send(f, "orders", status=201, key=k, quote_id=q["id"]) == order
    pay(f, order["id"])
    handover(f, order["id"])
    assert staff(f)["redemptions"][0]["net"] == "3000.00"
    reverse(f, order["id"])
    assert staff(f)["redemptions"] == [
        {"code": "TEA", "order": order["id"], "state": "refunded", "net": "0.00"}
    ]
    quote(f, status=409)


def test_access(flow: Flow) -> None:
    f = flow
    f.release()
    launch(f, consent=True)
    quote(f, who=2, status=403)
    for who in [2, 3]:
        cmd(f, "consent", who=who, member=True, locale="si", enabled=True, version=0)
    run(f, "access", member=owner(f), version=0, enabled=False)
    quote(f, who=2, status=403)
    quote(f, who=3)
    run(f, "access", member=owner(f), version=1, enabled=True)
    q = quote(f, who=2)
    cmd(f, "consent", who=2, member=True, locale="si", enabled=False, version=1)
    send(f, "orders", 2, 403, key=key(), quote_id=q["id"])
    assert not staff(f)["redemptions"]


def test_live_deployment_blocked(monkeypatch: pytest.MonkeyPatch) -> None:
    from pydantic import ValidationError

    from app.core.config import Settings

    monkeypatch.setenv("DEPLOYMENT", "production")
    with pytest.raises(ValidationError, match="deployment"):
        Settings()


def test_posting_immutable(flow: Flow) -> None:
    from sqlalchemy import delete
    from sqlalchemy.exc import DBAPIError

    from app.features.operations.models import Case

    f = flow
    row = run(f, "fund", reference="BANK", amount=500)
    step(f, step(f, row, "approve"), "post")
    for table in (Case, Journal):
        with pytest.raises(DBAPIError), Session(f.engine) as db, db.begin():
            db.execute(delete(table).where(table.outlet == f.src))
    assert staff(f)["available"] == "500.00"
