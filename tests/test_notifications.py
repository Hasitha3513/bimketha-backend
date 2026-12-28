from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_payments import get

from app.features.identity.models import Account
from app.features.orders.models import Event, NoticeRetry, Order
from app.features.orders.notifications import dispatch
from app.workers.notifications import drain


def setup_notice(f: Flow) -> tuple[str, UUID, UUID]:
    f.release()
    order = send(f, "orders", status=201, key=key(), quote_id=prepare(f))
    with Session(f.engine) as db:
        event, owner = db.execute(
            select(Event.id, Order.owner)
            .join(Order)
            .where(Order.id == UUID(order["id"]))
        ).one()
    return f"outlets/{f.src}/order-notices", event, owner


def test_inbox(flow: Flow) -> None:
    f = flow
    path, event, _ = setup_notice(f)
    read = f"{path}/{event}/read"
    assert get(f, path) == []
    send(f, read, status=404)
    with Session(f.engine) as db:
        assert dispatch(db, f.src)
        db.rollback()
    assert get(f, path) == []
    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(lambda _: drain(f.engine, 1, f.src), range(2))) == 1
    result = get(f, path)
    assert len(result) == 1 and result[0]["read_at"] is None
    assert get(f, path + "?page=1") == []
    assert get(f, path, 1) == []
    send(f, read, 1, 404)
    send(f, read.replace(f.src, f.dest), status=404)
    seen = send(f, read)
    assert seen["read_at"] and seen == send(f, read)
    send(f, "orders/" + seen["order_id"] + "/cancel", key=key(), reason="Changed")
    assert drain(f.engine, 5, f.src) == 1
    assert [e["state"] for e in get(f, path)] == ["cancelled", "pending"]
    send(f, f"{path}/{event}/retry", status=409, key=key(), cycle=0, reason="Invalid")


def failed_notice(f: Flow) -> tuple[str, UUID, UUID]:
    path, event, owner = setup_notice(f)
    with Session(f.engine) as db, db.begin():
        db.get_one(Account, owner).active = False
    for attempt in [1, 2, 3]:
        before = datetime.now(UTC)
        assert drain(f.engine, 2, f.src) == 1
        assert drain(f.engine, 1, f.src) == 0
        with Session(f.engine) as db, db.begin():
            e = db.get_one(Event, event)
            assert e.attempts == attempt and e.delivered is None
            if attempt < 3:
                assert e.due is not None
                delay = timedelta(seconds=30 * attempt)
                assert before + delay <= e.due <= datetime.now(UTC) + delay
                e.due = None
            else:
                assert e.due is None
    return path, event, owner


def test_recovery(flow: Flow) -> None:
    f = flow
    path, event, owner = failed_notice(f)
    queue = path + "/failed"
    retry = f"{path}/{event}/retry"
    assert get(f, queue, 1)[0]["failure"] == "recipient_unavailable"
    assert not get(f, queue, 1)[0]["can_retry"]
    get(f, queue, 0, 401)
    get(f, queue, 2, 403)
    get(f, queue, 3, 403)
    with Session(f.engine) as db, db.begin():
        db.get_one(Account, owner).active = True
    assert get(f, queue)[0]["can_retry"]
    assert get(f, path) == []
    reason = "Verified account"
    token = key()
    send(f, retry, 1, 403, key=token, cycle=0, reason=reason)
    send(f, retry.replace(f.src, f.dest), 2, 404, key=token, cycle=0, reason=reason)
    send(f, retry, status=409, key=token, cycle=1, reason=reason)
    send(f, retry, status=422, key=token, cycle=0, reason="")
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(
            lambda _: send(f, retry, key=token, cycle=0, reason=reason), range(2)
        )
    assert a == b and get(f, queue) == []
    send(f, retry, status=409, key=token, cycle=0, reason="Changed")
    send(f, retry, status=409, key=key(), cycle=0, reason=reason)
    assert drain(f.engine, 3, f.src) == 1
    assert a == send(f, retry, key=token, cycle=0, reason=reason)
    assert len(get(f, path)) == 1
    with Session(f.engine) as db:
        receipt = db.get_one(NoticeRetry, (owner, UUID(token)))
        receipt.reason = "Changed"
        with pytest.raises(DBAPIError):
            db.flush()
