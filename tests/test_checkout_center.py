from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_controls import launch
from test_delivery import pay, step
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import ADDRESS, PACK, key, prepare, send
from test_partners import activate
from test_payments import get

from app.features.orders.models import OrderReview

GIFT: dict[str, Any] = {
    "recipient": "Sample",
    "quantity": 2,
    "box": "Kraft",
    "ribbon": "Gold",
    "card": "Minimal",
    "kind": "giftpack",
    "surprise": True,
    "message": "Best wishes",
}


def test_frozen_choices(flow: Flow) -> None:
    f = flow
    f.release()
    ref = activate(f, "referrer")
    launch(f)
    a = send(f, "addresses", key=key(), **ADDRESS)
    line = send(f, "cart/line", outlet=f.src, units=2, version=0, **PACK)
    payload: dict[str, Any] = {
        "key": key(),
        "version": line["version"],
        "address_id": a["id"],
        "outlet": f.src,
        "coupon": "TEA",
    }
    for bad in (
        {"gift": {**GIFT, "quantity": 3}},
        {"gift": {**GIFT, "price": 1}},
        {"collection_site": f.dest},
        {"assist": key()},
    ):
        send(f, "quotes", status=422, selected=bad, **payload)
    selected = {"gift": GIFT, "ref": ref}
    q = send(f, "quotes", selected=selected, **payload)
    assert send(f, "quotes", selected=selected, **payload) == q
    send(f, "quotes", selected={}, status=409, **payload)
    assert q["options"]["selected"]["gift"] == GIFT and q["options"][
        "availability"
    ] == [9]
    assert q["options"]["partner_name"] == "Sample"
    assert q["saving"] == "200.00" and q["total"] == "3700.00"
    nonce = key()
    send(f, "orders", status=409, quote_id=q["id"], ref=key(), key=nonce)
    order = send(f, "orders", status=201, quote_id=q["id"], key=nonce)
    assert send(f, "orders", status=201, quote_id=q["id"], key=nonce) == order
    assert order["quote"] == q == get(f, "orders")[0]["quote"]
    payment = pay(f, order["id"])
    assert get(f, f"payments/{payment}/invoice")["snapshot"] == q
    assert f.free() == 7


def test_collection_version(flow: Flow) -> None:
    f = flow
    f.release()
    for outlet, who, kind, code in [
        (f.src, 0, "link", f.dest),
        (f.dest, 2, "site", f.src),
    ]:
        send(
            f,
            f"outlets/{outlet}/delivery/options",
            who,
            kind=kind,
            code=code,
            name="Branch",
            enabled=True,
            version=0,
            reason="Test",
            key=key(),
        )
    q = prepare(f, selected={"collection_site": f.dest})
    send(
        f,
        f"outlets/{f.dest}/delivery/options",
        2,
        kind="site",
        code=f.src,
        name="Changed",
        enabled=True,
        version=1,
        reason="Edit",
        key=key(),
    )
    send(f, "orders", status=409, quote_id=q, key=key())
    assert f.free() == 9
    fresh = prepare(f, selected={"collection_site": f.dest})
    order = send(f, "orders", status=201, quote_id=fresh, key=key())
    assert order["quote"]["options"]["site_name"] == "Changed"
    assert get(f, "deliveries")[0]["desk"] == f.dest


def test_center(flow: Flow) -> None:
    f = flow
    f.release()
    oid = send(f, "orders", status=201, quote_id=prepare(f), key=key())["id"]
    base = f"outlets/{f.src}/order-center"
    path = base + "/" + oid
    personal = f"orders/{oid}/activity"
    get(f, base, 2, 403)
    get(f, personal, 1, 404)
    assert get(f, f"outlets/{f.dest}/order-center", 2) == []
    row = get(f, base + "?kind=pending")[0]
    data: dict[str, Any] = {
        "action": "flag",
        "version": 0,
        "context": row["context"],
        "reason": "Staff only",
        "key": key(),
    }
    send(f, path, 0, 403, **data)
    send(f, f"outlets/{f.dest}/order-center/{oid}", 2, 404, **data)
    note = send(f, path, 1, **data)
    assert note == send(f, path, 1, **data)
    send(f, path, 1, 409, **{**data, "key": key()})
    pay(f, oid)
    step(f, oid, 0, "pick")
    assert not get(f, base + "?kind=pending")
    row = get(f, base + "?kind=exceptions")[0]
    view = get(f, personal)
    assert {k: row[k] for k in view} == view and "Staff only" not in str(view)
    assert view["payment"] == "paid" and view["fulfillment"] == "picked"
    assert {h["source"] for h in view["history"]} == {"fulfillment", "order", "payment"}
    send(
        f,
        path,
        1,
        409,
        action="acknowledge",
        version=1,
        key=key(),
        context=data["context"],
        reason="Stale",
    )
    for v, action in enumerate(["acknowledge", "resolve"], 1):
        send(
            f,
            path,
            1,
            action=action,
            version=v,
            key=key(),
            context=row["context"],
            reason="Checked",
        )
    assert not get(f, base + "?kind=exceptions")
    assert len(get(f, base + "?kind=paid&order_id=" + oid)[0]["notes"]) == 3
    assert get(f, personal) == view
    with pytest.raises(DBAPIError), Session(f.engine) as db:
        db.execute(delete(OrderReview).where(OrderReview.order_id == UUID(oid)))


def test_refund_enters_exception_queue(flow: Flow) -> None:
    f = flow
    f.release()
    order = send(f, "orders", status=201, key=key(), quote_id=prepare(f, selected={}))
    payment = pay(f, order["id"])
    base = f"outlets/{f.src}/order-center?kind=exceptions"
    assert not get(f, base, 1)
    send(f, f"payments/{payment}/refunds", reason="Private reason", key=key())
    row = get(f, base, 1)[0]
    assert row["review"] == "open" and row["issues"] == ["refund_pending"]
    assert "Private reason" not in str(row)
    assert get(f, "orders/" + order["id"] + "/activity")["refund"] == "pending"
