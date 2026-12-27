import hmac
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID

import pytest
from pydantic import SecretStr
from sqlalchemy import delete, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import ADDRESS, API, key, prepare, send

from app.features.finance.models import Invoice, Journal
from app.features.orders.models import Order
from app.features.orders.service import expire_one
from app.features.payments.models import Callback


def checkout(f: Flow) -> str:
    f.release()
    return str(send(f, "orders", status=201, key=key(), quote_id=prepare(f))["id"])


def get(f: Flow, path: str, who: int = 0, status: int = 200) -> Any:
    r = f.c.get(API + path, headers=f.headers(who))
    assert r.status_code == status, r.text
    return r.json()


def test_cash(flow: Flow) -> None:
    f = flow
    order = checkout(f)
    path = f"outlets/{f.src}/finance"
    fields: dict[str, Any] = {"order_id": order, "method": "cash", "key": key()}
    send(f, "payments", 1, 404, **fields)
    send(f, "payments", status=422, amount="1", **fields)
    p = send(f, "payments", status=201, **fields)
    assert send(f, "payments", status=201, **fields) == p
    send(f, "payments", status=409, order_id=order, key=fields["key"], method="sandbox")
    send(f, "payments", status=409, order_id=order, key=key(), method="cash")
    id = p["id"]
    assert get(f, "payments", 1) == []
    assert get(f, "payments")[0]["order_id"] == order
    assert get(f, f"outlets/{f.src}/payments", 1) == [p]
    get(f, path, 2, 403)
    get(f, path, 3, 403)
    send(f, f"payments/{id}/simulate", status=409)
    review = f"outlets/{f.src}/payments/{id}/review"
    for who in [0, 2, 3]:
        send(f, review, who, 403, action="approve", reason="check")
    send(f, review, 1, 409, action="post", reason="early")
    send(f, review, 1, action="approve", reason="verified")
    assert not get(f, path)["journals"]
    for _ in range(2):
        assert send(f, review, 1, action="post", reason="received")["state"] == "paid"
    assert f.free() == 7
    send(f, "orders/" + order + "/cancel", status=409, key=key(), reason="paid")
    count = key()
    for _ in range(2):
        assert (
            send(f, path + "/cash", key=count, counted="3190")["expected"] == "3200.00"
        )
    send(f, path + "/cash", status=409, key=count, counted="0")
    books = get(f, path)
    assert len(books["counts"]) == len(books["cases"]) == 1
    case = path + "/cases/" + books["cases"][0]["id"] + "/resolve"
    send(f, case, 0, 403, reason="own")
    send(f, case, 1, reason="recount")
    assert get(f, path)["cash"] == "3200.00"
    invoice = f"payments/{id}/invoice"
    get(f, invoice, 1, 404)
    snapshot = get(f, invoice)
    assert snapshot["snapshot"] == get(f, "orders/" + order)["quote"]
    refunds = f"payments/{id}/refunds"
    nonce = key()
    send(f, refunds, 1, 404, key=nonce, reason="foreign")
    r = send(f, refunds, key=nonce, reason="changed plans")
    assert r == send(f, refunds, key=nonce, reason="changed plans")
    send(f, refunds, status=409, key=key(), reason="duplicate")
    args: dict[str, Any] = {"refund_id": r["id"], "reason": "checked"}
    send(f, review, 0, 403, action="approve_refund", **args)
    send(f, review, 1, 409, action="post_refund", **args)
    send(f, review, 1, action="approve_refund", **args)
    assert f.free() == 7
    for _ in range(2):
        send(f, review, 1, action="post_refund", **args)
    assert f.free() == 9
    assert get(f, invoice) == snapshot
    assert get(f, "orders/" + order)["state"] == "refunded"
    books = get(f, path)
    a, b = books["journals"]
    assert b["reversal_of"] == a["id"] and a["amount"] == b["amount"] == "3200.00"
    assert a["credit"] == b["debit"] and b["credit"] == a["debit"] == "cash"
    assert float(books["cash"]) == 0


def test_transfer(flow: Flow) -> None:
    f = flow
    f.release()
    addr: dict[str, Any] = {**ADDRESS, "recipient": "A. Sample"}
    address = send(f, "addresses", key=key(), **addr)
    order = send(
        f,
        "orders",
        status=201,
        key=key(),
        quote_id=prepare(f, address_id=address["id"]),
    )["id"]
    data: dict[str, Any] = {
        "order_id": order,
        "key": key(),
        "method": "transfer",
        "receipt_total": "3200.00",
        "evidence": "Sample deposit slip",
    }
    send(f, "payments", status=422, reference="!", **data)
    p = send(f, "payments", status=201, reference="TEST-84", **data)
    review = f"outlets/{f.src}/payments/{p['id']}/review"
    send(f, review, 1, action="approve", reason="matched")
    assert send(f, review, 1, action="post", reason="verified")["state"] == "paid"
    assert get(f, f"outlets/{f.src}/finance")["journals"][0]["debit"] == "bank"
    assert (
        get(f, f"payments/{p['id']}/invoice")["snapshot"]["address"]["recipient"]
        == "A. Sample"
    )


def test_callback(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    order = checkout(f)
    p = send(f, "payments", status=201, order_id=order, key=key(), method="sandbox")
    event = {
        "id": key(),
        "order_id": order,
        "payment_id": p["id"],
        "outcome": "success",
        "amount": "3200.00",
        "currency": "LKR",
    }
    secret = key()

    def post(status: int = 200, offset: int = 0, **changes: str) -> str:
        body = json.dumps(event | changes).encode()
        ts = str(int(time.time()) + offset)
        signature = hmac.digest(
            secret.encode(), ts.encode() + b"." + body, "sha256"
        ).hex()
        r = f.c.post(
            API + "payments/callback",
            content=body,
            headers={
                "Content-Type": "application/json",
                "X-Timestamp": ts,
                "X-Signature": signature,
            },
        )
        assert r.status_code == status, r.text
        return str(r.json().get("result"))

    config = f.c.app.state.config  # type: ignore[attr-defined]
    monkeypatch.setattr(config, "sandbox_callback_secret", None)
    post(503)
    monkeypatch.setattr(config, "sandbox_callback_secret", SecretStr(key()))
    post(401)
    monkeypatch.setattr(config, "sandbox_callback_secret", SecretStr(secret))
    post(401, -360)
    changes: list[dict[str, Any]] = [
        {"currency": "USD"},
        {"amount": "1"},
        {"order_id": key()},
    ]
    for delta in changes:
        assert post(id=key(), **delta) == "mismatch"
    path = f"outlets/{f.src}/finance"
    assert not get(f, path)["journals"]
    with ThreadPoolExecutor(2) as pool:
        assert list(pool.map(lambda _: post(), range(2))) == ["paid", "paid"]
    post(409, amount="1")
    assert post(id=key(), outcome="failed") == "ignored"
    assert get(f, "orders/" + order)["state"] == "paid"
    books = get(f, path)
    assert len(books["journals"]) == 1 and len(books["cases"]) == 3
    events = f"outlets/{f.src}/payments/events"
    get(f, events, 2, 403)
    assert {e["id"] for e in get(f, events, 1) if e["result"] == "mismatch"} == {
        c["reference"] for c in books["cases"]
    }
    for model in (Invoice, Journal, Callback):
        with Session(f.engine) as db, pytest.raises(DBAPIError):
            db.execute(delete(model).where(model.payment_id == UUID(p["id"])))


def test_expired(flow: Flow) -> None:
    f = flow
    order = checkout(f)
    p = send(f, "payments", status=201, order_id=order, key=key(), method="sandbox")
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Order)
            .where(Order.id == UUID(order))
            .values(expires=datetime.now(UTC) - timedelta(seconds=10))
        )
    for _ in range(2):
        assert send(f, "payments/" + p["id"] + "/simulate")["result"] == "late"
    books = get(f, f"outlets/{f.src}/finance")
    assert not books["journals"] and len(books["cases"]) == 1
    assert get(f, "orders/" + order)["state"] == "expired"
    with Session(f.engine) as db, db.begin():
        assert expire_one(db)
    assert f.free() == 9


def test_rollback_retry_and_rejection(
    flow: Flow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from fastapi import HTTPException

    from app.features.finance import service

    f = flow
    order = checkout(f)
    p = send(f, "payments", status=201, order_id=order, key=key(), method="sandbox")
    path = "payments/" + p["id"]

    def fail(*args: Any) -> None:
        raise HTTPException(503)

    with monkeypatch.context() as patch:
        patch.setattr(service, "capture", fail)
        send(f, path + "/simulate", status=503)
    assert get(f, "orders/" + order)["state"] == "pending"
    assert get(f, "payments") == [p]
    assert f.get("inventory")["allocations"][0]["expires"]
    get(f, path + "/invoice", status=404)
    assert send(f, path + "/simulate")["result"] == "paid"
    assert f.get("inventory")["allocations"][0]["expires"] is None
    r = send(f, path + "/refunds", key=key(), reason="mistake")
    review = f"outlets/{f.src}/{path}/review"
    send(f, review, 1, action="reject_refund", refund_id=r["id"], reason="reviewed")
    send(f, path + "/refunds", key=key(), reason="new request")
    send(f, review, 1, 409, action="approve_refund", refund_id=r["id"], reason="stale")
    assert get(f, "payments")[0]["refund"]["state"] == "pending"


def test_decline_retry_and_recall(flow: Flow) -> None:
    from app.features.payments.schemas import ProviderEvent
    from app.features.payments.service import callback

    f = flow
    order = checkout(f)
    p = send(f, "payments", status=201, order_id=order, key=key(), method="sandbox")
    with Session(f.engine) as db, db.begin():
        event = ProviderEvent.model_validate(
            {
                "id": key(),
                "order_id": order,
                "payment_id": p["id"],
                "currency": "LKR",
                "amount": "3200",
                "outcome": "failed",
            }
        )
        assert callback(db, event).result == "failed"
    retry = send(f, "payments", status=201, order_id=order, key=key(), method="sandbox")
    assert send(f, "payments/" + p["id"] + "/simulate")["result"] == "late"
    f.post("warehouse", "recall_source", order=f.order, who=1)
    assert send(f, "payments/" + retry["id"] + "/simulate")["result"] == "late"
    books = get(f, f"outlets/{f.src}/finance")
    assert len(books["cases"]) == 2 and not books["journals"]
