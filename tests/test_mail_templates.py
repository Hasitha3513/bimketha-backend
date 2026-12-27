from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_notifications import setup_notice
from test_order_mail import consent, path
from test_orders import key, send
from test_payments import get

from app.features.governance.models import Grant
from app.features.orders.models import MailTemplateEvent
from app.workers.notifications import drain


def endpoint(f: Flow) -> str:
    return path(f) + "/templates"


def write(
    f: Flow, action: str, v: int, who: int = 0, status: int = 200, **fields: Any
) -> Any:
    return send(
        f,
        endpoint(f),
        who,
        status,
        action=action,
        version=v,
        reason="Test",
        key=key(),
        **fields,
    )


def publish(f: Flow, v: int, title: str) -> None:
    copy = get(f, endpoint(f))["defaults"]
    copy["en"]["subject"] = title
    write(f, "draft", v, content=copy)
    write(f, "submit", v + 1)
    write(f, "approve", v + 2, 1)
    assert (get(f, endpoint(f))["published"] is None) == (v == 0)
    write(f, "publish", v + 3)


def test_pin(flow: Flow) -> None:
    f = flow
    consent(f)
    publish(f, 0, "First edition")
    _, _, _ = setup_notice(f)
    publish(f, 4, "Replacement")
    drain(f.engine, outlet=f.src)
    (row,) = get(f, path(f) + "/history")
    assert "Subject: First edition" in row["attempts"][0]["message"]
    send(f, "orders/" + row["order_id"] + "/cancel", key=key(), reason="Changed")
    drain(f.engine, outlet=f.src)
    assert (
        "Subject: Replacement"
        in get(f, path(f) + "/history")[0]["attempts"][0]["message"]
    )
    with Session(f.engine) as db:
        row = db.get_one(
            MailTemplateEvent, UUID(get(f, endpoint(f))["published"]["id"])
        )
        row.reason = "edited"
        with pytest.raises(DBAPIError):
            db.flush()


def test_review(flow: Flow) -> None:
    f = flow
    p = endpoint(f)
    get(f, p, 2, 403)
    get(f, p, 3, 403)
    d = get(f, p)
    copy = d["defaults"]
    write(f, "draft", 0, 1, 403, content=copy)
    token = key()

    def save(_: int) -> Any:
        return send(
            f, p, action="draft", reason="Sample", version=0, content=copy, key=token
        )

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(save, range(2))
    assert a == b and len(get(f, p)["history"]) == 1
    send(
        f,
        p,
        status=409,
        action="draft",
        reason="Different",
        version=0,
        content=copy,
        key=token,
    )
    write(f, "submit", 0, status=409)
    write(f, "submit", 1)
    write(f, "approve", 2, status=403)
    write(f, "publish", 2, status=409)
    write(f, "reject", 2, 1)
    write(f, "draft", 3, content=copy)
    write(f, "submit", 4)
    write(f, "approve", 5, 1)
    write(f, "publish", 6, 1, 403)
    with Session(f.engine) as db, db.begin():
        grant = db.scalars(
            select(Grant).where(Grant.outlet == f.src, Grant.role == "reviewer")
        ).one()
        grant.revoked = True
    write(f, "publish", 6, status=403)
    write(f, "withdraw", 6)
    assert get(f, p)["published"] is None


def test_preview(flow: Flow) -> None:
    f = flow
    p = endpoint(f)
    copy = get(f, p)["defaults"]
    for locale in ("en", "si", "ta"):
        for state in ("pending", "paid", "cancelled", "expired", "refunded"):
            trial = send(f, p + "/preview", 1, content=copy, locale=locale, state=state)
            assert str(UUID(int=1)) in trial["body"] and "{" not in trial["body"]
    assert not get(f, p)["history"]
    for body in (
        "{state}",
        "{order_id}",
        "{order_id}{state}{name}",
        "{state}{state}{order_id}",
    ):
        copy["si"]["body"] = body
        write(f, "draft", 0, status=422, content=copy)
    copy = get(f, p)["defaults"]
    copy["ta"]["subject"] = "Hello\r\nBcc: invalid"
    write(f, "draft", 0, status=422, content=copy)
