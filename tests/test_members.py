from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_payments import get

from app.features.customers import members
from app.features.customers.models import MemberEvent
from app.features.inventory.commands import now


def path(f: Flow) -> str:
    return f"outlets/{f.src}/membership"


def issue(f: Flow, kind: str) -> str:
    target = send(
        f,
        path(f),
        action="issue",
        owner=get(f, "auth/me", 2)["id"],
        kind=kind,
        amount="100",
        reason="Test",
        expires=(now() + timedelta(hours=1)).isoformat(),
        key=key(),
    )["id"]
    for action, who, status in [
        ("approve", 0, 403),
        ("post", 1, 409),
        ("approve", 1, 200),
        ("post", 1, 200),
    ]:
        send(
            f,
            path(f),
            who,
            status,
            action=action,
            target=target,
            reason="Review",
            key=key(),
        )
    return str(target)


@pytest.mark.parametrize("kind", ["wallet", "voucher", "gift_card"])
def test_statements(flow: Flow, kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    t = issue(f, kind)
    get(f, path(f) + "?staff=true", 2, 403)
    assert not get(f, path(f), 3)["instruments"]
    data: dict[str, Any] = {
        "action": "spend",
        "target": t,
        "version": 0,
        "amount": "65.25",
        "key": key(),
    }
    send(f, path(f), 3, 404, **data)
    send(f, path(f).replace(f.src, f.dest), 2, 404, **data)
    send(f, path(f), 2, 409, **{**data, "amount": 101})
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: send(f, path(f), 2, **data), range(2))
    assert a == b
    send(f, path(f), 2, 409, **{**data, "amount": 1})
    send(f, path(f), 2, 409, **{**data, "key": key()})
    assert get(f, path(f), 2)["totals"][kind] == "34.75"
    for who, status in [(2, 403), (1, 200), (1, 409)]:
        send(
            f,
            path(f),
            who,
            status,
            action="refund",
            reason="Reversal",
            target=a["id"],
            key=key(),
        )
    view = get(f, path(f), 2)
    assert view["totals"][kind] == "100.00"
    assert [m["action"] for m in view["instruments"][0]["entries"]] == [
        "issue",
        "spend",
        "refund",
    ]
    monkeypatch.setattr(members, "now", lambda: now() + timedelta(hours=2))
    assert get(f, path(f), 2)["instruments"][0]["expired"] == "100.00"
    assert get(f, path(f), 2)["totals"][kind] == "0"
    send(f, path(f), 2, 409, **{**data, "version": 2, "key": key()})
    with pytest.raises(DBAPIError), Session(f.engine) as db:
        db.execute(delete(MemberEvent).where(MemberEvent.id == UUID(t)))


def test_application(flow: Flow) -> None:
    f = flow
    data: dict[str, Any] = {"action": "apply", "role": "referrer", "note": "Request"}
    t = send(f, path(f), 2, key=key(), **data)["id"]
    send(f, path(f), 2, 409, key=key(), **data)
    assert not get(f, path(f), 3)["cases"]
    assert get(f, path(f) + "?staff=true")["cases"][0]["id"] == t
    send(f, path(f), 1, key=key(), action="approve", reason="Reviewed", target=t)
    assert get(f, path(f), 2)["cases"][0]["state"] == "approved"
    assert not get(f, "partners?outlet=" + f.src, 2)["agreements"]


def test_interests(flow: Flow) -> None:
    f = flow
    p = path(f).replace("membership", "interests")
    send(f, p, 2, 403, action="visit", slug="black", version=0)
    send(f, p, 2, version=0, history=True, alerts=True, offers=True)
    send(f, p, 2, action="visit", slug="black", version=1)
    v = send(f, p, 2, action="watch", slug="black", version=1)
    assert v["suggestions"] == v["recent"] == v["watches"] == ["black"]
    assert not get(f, p, 3)["recent"]
    send(f, p, 2, version=2, history=False, alerts=False, offers=False)
    send(f, p, 2, 409, action="watch", slug="black", version=1)
    v = get(f, p, 2)
    assert v["recent"] == v["watches"] == v["suggestions"] == v["notices"] == []


def test_tier_recomputed_from_net_loyalty(flow: Flow) -> None:
    from decimal import Decimal

    from app.features.partners import rewards

    f = flow
    owner = UUID(get(f, "auth/me", 2)["id"])
    assert get(f, path(f), 2)["tier"] == "Green"
    for amount, tier in [(250, "Silver"), (750, "Gold")]:
        source = UUID(key())
        with Session(f.engine) as db, db.begin():
            rewards.append(db, f.src, owner, source, "loyalty", Decimal(amount), 1)
        assert get(f, path(f), 2)["tier"] == tier
    with Session(f.engine) as db, db.begin():
        rewards.reverse(db, f.src, source)
    v = get(f, path(f), 2)
    assert v["tier"] == "Silver" and v["loyalty"] == v["points"] == "250.00"


def test_concurrent_distinct_spends(flow: Flow) -> None:
    f = flow
    target = issue(f, "gift_card")

    def spend(_: int) -> int:
        return int(
            f.c.post(
                "/api/v1/" + path(f),
                headers=f.headers(2),
                json={
                    "target": target,
                    "action": "spend",
                    "amount": 75,
                    "version": 0,
                    "key": key(),
                },
            ).status_code
        )

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(spend, range(2))) == [200, 409]
    assert get(f, path(f), 2)["totals"]["gift_card"] == "25"
