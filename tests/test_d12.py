from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_d10 import prepare as roles
from test_delivery import pay, step
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_payments import get

from app.features.delivery import collection
from app.features.delivery.models import Step
from app.features.inventory.commands import now
from app.features.orders.models import Event
from app.workers.notifications import drain


def policy(f: Flow, **settings: Any) -> None:
    u = f"outlets/{f.src}/collection-policy"
    v = get(f, u)["version"]
    data = {"version": v, "rules": settings, "action": "propose", "reason": "Sandbox"}
    send(f, u, 1, 403, **data)
    r = send(f, u, **data)
    send(f, u, 0, 409, **data)
    send(f, u, 0, 403, action="approve", revision=r["id"], reason="Test")
    send(f, u, 1, action="approve", revision=r["id"], reason="Test")


def start(f: Flow, cross: bool = False, prepaid: bool = True, **kw: Any) -> str:
    f.release()
    if cross:
        for outlet, kind, code, who in [
            (f.src, "link", f.dest, 0),
            (f.dest, "site", f.src, 2),
        ]:
            send(
                f,
                f"outlets/{outlet}/delivery/options",
                who,
                key=key(),
                kind=kind,
                code=code,
                version=0,
                name="Test",
                enabled=True,
                reason="Test",
            )
    roles(f)
    policy(f, **kw)
    id = str(
        send(
            f,
            "orders",
            status=201,
            quote_id=prepare(f),
            key=key(),
            collection_site=f.dest if cross else None,
        )["id"]
    )
    if cross:
        send(f, "payments", status=422, order_id=id, key=key(), method="cod")
    if prepaid:
        pay(f, id)
    else:
        send(f, "payments", status=201, key=key(), order_id=id, method="cod")
    step(f, id, 0, "pick")
    step(f, id, 1, "pack")
    return id


def issue(f: Flow, id: str, v: int, status: int = 200, who: int = 0, **kw: Any) -> Any:
    return send(
        f,
        "orders/" + id + "/pickup-pass",
        who,
        status,
        version=v,
        reason="Release",
        key=key(),
        **kw,
    )


def test_release(flow: Flow) -> None:
    f = flow
    id = start(f, capacity=1)
    assert not get(f, "local-pickup?outlet=" + f.src)
    step(f, id, 2, "collect", 3, 403, proof="Attempt")
    step(f, id, 2, "unpick", 3, 409)
    issue(f, id, 2, 404, 3)
    old = issue(f, id, 2)["code"]
    code = issue(f, id, 3, delegate="REF-A")["code"]
    step(f, id, 4, "collect", 3, 403, proof="Receipt", pickup_code=old)
    step(f, id, 4, "collect", 3, 403, proof="Receipt", pickup_code=code)
    nonce = key()

    def collect(_: int) -> Any:
        return step(
            f,
            id,
            4,
            "collect",
            3,
            key=nonce,
            proof="Receipt",
            delegate="REF-A",
            pickup_code=code,
        )

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(collect, range(2))
    assert a == b and a["stage"] == "delivered"
    step(f, id, 5, "collect", 3, 409, proof="Again", delegate="REF-A", pickup_code=code)
    assert get(f, "local-pickup?outlet=" + f.src)
    assert code not in str(get(f, f"outlets/{f.src}/delivery", 3))
    assert code not in str(get(f, "deliveries"))
    with Session(f.engine) as db:
        assert code not in str(
            list(db.scalars(select(Step.data).filter_by(order_id=UUID(id))))
        )


def test_cross(flow: Flow) -> None:
    f = flow
    id = start(f, True, capacity=1, delegates=False)
    assert not get(f, "collection-sites?outlet=" + f.src)
    issue(f, id, 2, 409)
    step(f, id, 2, "send_pickup", proof="Courier")
    step(f, id, 3, "accept_pickup", 3, 404, proof="Arrival")
    step(f, id, 3, "accept_pickup", 2, proof="Arrival")
    policy(f, delegates=True, hours=72)
    issue(f, id, 4, 403, delegate="Delegate")
    code = issue(f, id, 4)["code"]
    assert get(f, "deliveries")[0]["pickup"]["hours"] == 48
    step(f, id, 5, "collect", 3, 404, proof="Proof", pickup_code=code)
    step(f, id, 5, "collect", 2, proof="Proof", pickup_code=code)
    assert f.free() == 7


@pytest.mark.parametrize("prepaid", [True, False])
def test_expiry(flow: Flow, monkeypatch: pytest.MonkeyPatch, prepaid: bool) -> None:
    f = flow
    id = start(f, prepaid=prepaid)
    code = issue(f, id, 2)["code"]
    step(f, id, 3, "uncollected", 3, 409, proof="Early")
    monkeypatch.setattr(collection, "now", lambda: now() + timedelta(hours=25))
    for _ in range(2):
        drain(f.engine, outlet=f.src)
    with Session(f.engine) as db:
        notices = list(
            db.scalars(
                select(Event).where(
                    Event.order_id == UUID(id), Event.state.contains("pickup reminder")
                )
            )
        )
        assert len(notices) == 1 and notices[0].delivered
    monkeypatch.setattr(collection, "now", lambda: now() + timedelta(hours=49))
    issue(f, id, 3, 409)
    step(f, id, 3, "collect", 3, 409, proof="Receipt", pickup_code=code)
    step(f, id, 3, "uncollected", proof="Sealed")
    assert f.free() == 7
    step(f, id, 4, "inspect", restock=True)
    step(f, id, 5, "approve", 3, 403)
    step(f, id, 5, "approve", 1)
    step(f, id, 6, "post", 1)
    assert f.free() == 9
    assert get(f, "orders/" + id)["state"] == ("refunded" if prepaid else "cancelled")


def test_incident(flow: Flow) -> None:
    f = flow
    id = start(f, True)
    step(f, id, 2, "send_pickup", proof="Dispatch")
    step(f, id, 3, "pickup_missing", proof="Case")
    step(f, id, 4, "accept_pickup", 2, 409, proof="Desk")
    step(f, id, 4, "resolve_pickup", 3, 403, proof="Evidence")
    step(f, id, 4, "resolve_pickup", 1, proof="Recovered")
    assert get(f, "deliveries")[0]["stage"] == "held"


def test_return_to_source(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    id = start(f, cross=True)
    step(f, id, 2, "send_pickup", proof="Sent")
    step(f, id, 3, "accept_pickup", 2, proof="Received")
    step(f, id, 4, "return_pickup", 2, 409, proof="Early")
    monkeypatch.setattr(collection, "now", lambda: now() + timedelta(hours=49))
    step(f, id, 4, "uncollected", 3, 409, proof="Not received")
    step(f, id, 4, "return_pickup", 2, proof="Sent back")
    step(f, id, 5, "uncollected", proof="Arrived")
    assert get(f, "deliveries")[0]["stage"] == "held"


def test_local_switch(flow: Flow) -> None:
    f = flow
    f.release()
    roles(f)
    policy(f, local=False, cross=False)
    assert not get(f, "local-pickup?outlet=" + f.src)
    send(f, "orders", status=409, key=key(), quote_id=prepare(f))
    assert f.free() == 9
    send(
        f,
        f"outlets/{f.src}/collection-policy",
        status=422,
        action="propose",
        version=1,
        reason="Bad reminder",
        rules={"hours": 24, "reminder": 24},
    )
