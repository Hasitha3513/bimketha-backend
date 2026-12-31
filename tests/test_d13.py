from typing import Any

from test_catalog import shop as shop  # noqa: PLC0414
from test_d10 import prepare as roles
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import send
from test_partners import activate, handover, mine, reverse, sale
from test_payments import get


def policy(f: Flow, **settings: Any) -> None:
    u = f"outlets/{f.src}/referral-policy"
    v = get(f, u)["version"]
    data = {"version": v, "rules": settings, "action": "propose", "reason": "Sandbox"}
    send(f, u, 1, 403, **data)
    r = send(f, u, **data)
    send(f, u, 0, 409, **data)
    send(f, u, 0, 403, action="approve", revision=r["id"], reason="Test")
    send(f, u, 1, action="approve", revision=r["id"], reason="Test")


def test_review(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "referrer")
    roles(f)
    policy(f, points=73, days=0)
    id = sale(f, code)
    handover(f, id)
    handover(f, sale(f, code))
    path = f"outlets/{f.src}/referral-"
    rows = get(f, path + "policy")["claims"]
    assert len(rows) == 1 and rows[0]["source"] == id
    assert float(mine(f)["points"]) == 0
    args = {"action": "clear", "reason": "Evidence", "source": id, "state": "pending"}
    send(f, path + "review", 0, 403, **args)
    send(f, path + "review", 1, 200, **args)
    send(f, path + "review", 1, 409, **args)
    assert float(mine(f)["points"]) == 73
    reverse(f, id)
    assert float(mine(f)["points"]) == 0


def test_hold(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=3)
    roles(f)
    policy(f, rate=500)
    id = sale(f, code)
    handover(f, id)
    path = f"outlets/{f.src}/referral-"
    claim = get(f, path + "policy")["claims"][0]
    assert float(claim["amount"]) == 80
    send(
        f,
        path + "review",
        1,
        409,
        action="clear",
        source=id,
        state="pending",
        reason="Early",
    )
    send(
        f,
        path + "review",
        1,
        action="hold",
        source=id,
        state="pending",
        reason="Linked accounts",
    )
    assert get(f, path + "policy")["claims"][0]["state"] == "held"


def test_pos_sync(flow: Flow) -> None:
    from test_d01 import register
    from test_pos import bill, sync

    f = flow
    shift, code = register(f)
    policy(f, days=0, rate=625)
    ticket = bill(shift, agent=code, buyer=get(f, "auth/me", 3)["id"], outlet_version=2)
    assert sync(f, ticket)[0]["status"] == "accepted"
    assert sync(f, ticket)[0]["status"] == "already_processed"
    path = f"outlets/{f.src}/referral-"
    rows = get(f, path + "policy")["claims"]
    assert len(rows) == 1 and rows[0]["channel"] == "sync"
    assert float(rows[0]["amount"]) == 200
    send(
        f,
        path + "review",
        0,
        403,
        action="clear",
        source=rows[0]["source"],
        state="pending",
        reason="Cashier",
    )
    send(
        f,
        path + "review",
        1,
        action="clear",
        source=rows[0]["source"],
        state="pending",
        reason="Verified",
    )


def test_channels(flow: Flow) -> None:
    from test_d01 import register
    from test_pos import bill, sync

    f = flow
    shift, code = register(f)
    policy(f, offline=False)
    ticket = bill(shift, agent=code, buyer=get(f, "auth/me", 3)["id"], outlet_version=2)
    assert sync(f, ticket)[0]["status"] == "accepted"
    assert get(f, f"outlets/{f.src}/referral-policy")["claims"] == []


def test_alias_hold(flow: Flow) -> None:
    from uuid import UUID, uuid4

    from sqlalchemy.orm import Session

    from app.features.identity.models import Account

    f = flow
    f.release()
    code = activate(f, "referrer")
    roles(f)
    policy(f, days=0)
    id = sale(f, code)
    handover(f, id)
    path = f"outlets/{f.src}/referral-"
    with Session(f.engine) as db, db.begin():
        offset = uuid4().hex
        for i, email in [
            (0, f"{offset}shared+buyer@gmail.com"),
            (2, f"{offset}sh.ared@gmail.com"),
        ]:
            db.get_one(Account, UUID(get(f, "auth/me", i)["id"])).email = email
    assert get(f, path + "policy")["claims"][0]["flags"]
    send(
        f,
        path + "review",
        1,
        409,
        action="clear",
        source=id,
        state="pending",
        reason="Alias",
    )
    send(
        f, path + "review", 1, action="hold", source=id, state="pending", reason="Alias"
    )
    send(
        f,
        path + "review",
        1,
        403,
        action="clear",
        source=id,
        state="held",
        reason="Conflict",
    )


def test_blocked_web(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "agent", rate=5)
    roles(f)
    policy(f, web=False)
    handover(f, sale(f, code))
    assert not get(f, f"outlets/{f.src}/referral-policy")["claims"]
    assert float(mine(f)["available"]) == 0


def test_register_return(flow: Flow) -> None:
    from test_d01 import register
    from test_pos import act, bill, path

    f = flow
    shift, code = register(f)
    policy(f, days=0)
    outlet = f"outlets/{f.src}/referral-"
    sale_id = send(
        f,
        path(f) + "/receipts",
        **bill(shift, agent=code, buyer=get(f, "auth/me", 3)["id"], outlet_version=2),
    )["sale"]["id"]
    assert get(f, outlet + "policy")["claims"][0]["channel"] == "pos"
    reversal = act(f, "reverse", shift=shift, receipt=sale_id, restock=True)["id"]
    send(
        f,
        outlet + "review",
        1,
        409,
        action="clear",
        source=sale_id,
        state="pending",
        reason="Return open",
    )
    act(f, "approve", 1, review=reversal)
    act(f, "post", 1, review=reversal)
    assert not get(f, outlet + "policy")["claims"]


def test_policy_effective_at_delivery(flow: Flow) -> None:
    f = flow
    f.release()
    code = activate(f, "referrer")
    roles(f)
    policy(f, minimum=1601)
    handover(f, sale(f, code))
    path = f"outlets/{f.src}/referral-"
    assert not get(f, path + "policy")["claims"]
    id = sale(f, code)
    policy(f, minimum=1600, points=88, days=0)
    handover(f, id)
    policy(f, points=99)
    row = get(f, path + "policy")["claims"][0]
    assert float(row["amount"]) == 88
    send(
        f,
        path + "review",
        1,
        action="clear",
        source=id,
        state="pending",
        reason="Confirmed",
    )
    assert float(mine(f)["points"]) == 88
