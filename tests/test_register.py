from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import cmd, mine, owner
from test_payments import get
from test_pos import act, bill, path, setup, sync

from app.features.governance.models import Grant
from app.features.inventory.commands import now


def test_register_authority(flow: Flow) -> None:
    f = flow
    s = setup(f)
    assert get(f, path(f))["lots"][0]["available"] == 9
    act(f, "open", device="UNKNOWN", opening=0, status=409)
    sale = path(f) + "/receipts"
    send(f, sale, 2, 403, **bill(s))
    b = bill(s)
    b["items"][0]["revision"] = key()
    send(f, sale, status=409, **b)
    assert sync(f, b)[0]["reason"] == "price"
    send(f, sale, status=409, **bill(s, 10, cash=16000))
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Grant)
            .where(Grant.outlet == f.src, Grant.role == "manager")
            .values(expires=now() - timedelta(seconds=1))
        )
    send(f, sale, status=403, **bill(s))
    assert f.free() == 9


def test_held_bill_and_discount(flow: Flow) -> None:
    f = flow
    s = setup(f)
    sale = path(f) + "/receipts"
    b = bill(s, method="qr", cash=2700, electronic=400)
    held = act(f, "hold", shift=s, items=b["items"])["id"]
    act(f, "close", status=409, shift=s, amount=100, version=0)
    act(f, "resume", 1, 403, review=held)
    assert act(f, "resume", review=held)["review"]["payload"]["items"][0]["units"] == 2
    act(f, "resume", status=409, review=held)
    discount = act(f, "discount", shift=s, items=b["items"], amount=100)["id"]
    b.update(discount=discount, saving=100)
    act(f, "approve", status=403, review=discount)
    send(f, sale, status=409, **b)
    act(f, "approve", 1, review=discount)
    act(f, "post", 1, 409, review=discount)
    send(f, sale, status=409, **{**b, "saving": 200})
    send(f, sale, status=409, **{**b, "cash": 2699})
    send(f, sale, status=409, **{**b, "items": bill(s, 1)["items"]})
    assert f.free() == 9
    r = send(f, sale, **b)["sale"]
    assert (
        r["method"] == "qr"
        and float(r["total"]) == 3100
        and r["lines"][0]["lots"][0]["units"] == 2
    )
    assert send(f, sale, **b)["status"] == "already_processed"
    send(f, sale, status=409, **{**b, "client_id": key()})
    assert f.free() == 7 and len(get(f, path(f))["postings"]) == 2


def test_pos_member_and_reversal(flow: Flow) -> None:
    f = flow
    s = setup(f)
    user = owner(f)
    sale = path(f) + "/receipts"
    lookup = path(f) + "/member"
    send(f, lookup, status=404, shift=s, member=key())
    send(f, lookup, 2, 403, shift=s, member=user)
    send(f, sale, **bill(s, member=user))
    assert float(send(f, lookup, shift=s, member=user)["available"]) == 32
    rid = cmd(f, "redeem", 2, amount=20)["id"]
    b = bill(
        s,
        member=user,
        redemption=rid,
        points=20,
        cash=0,
        electronic=3180,
        method="card",
    )
    send(f, sale, status=409, **b)
    cmd(f, "approve", 1, request=rid)
    send(f, sale, status=409, **{**b, "points": 21, "electronic": 3179})
    r = send(f, sale, **b)["sale"]
    assert float(r["points"]) == 20 and float(mine(f)["points"]) == 43
    send(f, sale, status=409, **{**b, "client_id": key()})
    cmd(f, "post", 1, 409, request=rid)
    req = act(f, "reverse", shift=s, receipt=r["id"], restock=True)["id"]
    act(f, "approve", 1, review=req)
    act(f, "post", 1, review=req)
    assert float(mine(f)["points"]) == 32 and f.free() == 7


def test_double_reconnect(flow: Flow) -> None:
    f = flow
    s = setup(f)
    b = bill(s)
    for expected in ["accepted", "already_processed", "already_processed"]:
        assert sync(f, b)[0]["status"] == expected
    state = get(f, path(f))
    assert len(state["receipts"]) == len(state["postings"]) == 1
    assert float(state["shifts"][0]["expected"]) == 3300 and f.free() == 7
