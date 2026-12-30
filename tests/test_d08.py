from typing import Any

from test_catalog import shop as shop  # noqa: PLC0414
from test_d06 import apply as delivery_rules
from test_d06 import book, fixture, purchase
from test_d10 import prepare
from test_d10_boundaries import change, post
from test_delivery_desk import move
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_payments import checkout, get
from test_pos import act, bill, path, setup


def url(f: Flow) -> str:
    return f"outlets/{f.src}/refund-policy"


def apply(f: Flow, **settings: Any) -> None:
    v = get(f, url(f))["version"]
    p = send(
        f, url(f), action="propose", version=v, reason="Set limits", rules=settings
    )
    send(f, url(f), 1, action="approve", revision=p["id"], reason="Reviewed")


def test_owner_and_review(flow: Flow) -> None:
    f = flow
    prepare(f)
    get(f, url(f), 3, 403)
    args: dict[str, Any] = {
        "action": "propose",
        "version": 0,
        "reason": "Set",
        "rules": {"partial": False},
    }
    send(f, url(f), 1, 403, **args)
    for invalid in [
        {"branch": 50001},
        {"pos_days": 0},
        {"full": 1},
        {"difference": -1},
        {"unknown": 1},
    ]:
        send(f, url(f), 0, 422, **{**args, "rules": invalid})
    proposal = send(f, url(f), **args)
    send(f, url(f), 0, 409, **args)
    assert not get(f, url(f))["history"]
    approve: dict[str, Any] = {
        "action": "approve",
        "revision": proposal["id"],
        "reason": "Check",
    }
    send(f, url(f), 0, 403, **approve)
    apply(f, branch=42)
    send(f, url(f), 1, 409, **approve)
    panel = get(f, url(f))
    assert (
        panel["pending"] is None
        and panel["history"][0]["proposal"]["rules"]["branch"] == "42"
    )


def test_cumulative_and_recheck(flow: Flow) -> None:
    f = flow
    order = checkout(f)
    prepare(f)
    post(f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10)
    apply(f, branch=2000, partial=False)
    pid = send(f, "payments", status=201, order_id=order, key=key(), method="sandbox")[
        "id"
    ]
    send(f, f"payments/{pid}/simulate")
    request = f"payments/{pid}/refunds"
    review = f"outlets/{f.src}/payments/{pid}/review"
    send(f, request, 0, 409, key=key(), reason="One", line=0, units=1)
    apply(f, branch=2000)
    r = send(f, request, key=key(), reason="One", line=0, units=1)
    args: dict[str, Any] = {"refund_id": r["id"], "reason": "Reviewed"}
    send(f, review, 1, action="approve_refund", **args)
    send(f, review, 1, 422, action="post_refund", **args)
    apply(f, partial=False)
    send(f, review, 1, 409, action="post_refund", reference="Case", **args)
    apply(f, branch=2000)
    for _ in range(2):
        result = send(f, review, 1, action="post_refund", reference="Case", **args)
        assert len(result["adjustments"]) == 1
    r = send(f, request, key=key(), reason="Balance")
    send(
        f,
        review,
        1,
        403,
        action="approve_refund",
        refund_id=r["id"],
        reason="Combined exceeds cap",
    )


def test_till(flow: Flow) -> None:
    f = flow
    s = setup(f)
    prepare(f)
    apply(f)
    sale = send(f, path(f) + "/receipts", **bill(s, cash="3000", electronic="400"))[
        "sale"
    ]
    args: dict[str, Any] = {"shift": s, "receipt": sale["id"], "restock": True}
    act(f, "reverse", 0, 409, **args)
    req = act(f, "reverse", sealed=True, **args)["id"]
    act(f, "approve", 1, review=req)
    act(f, "post", 1, 422, review=req)
    apply(f, restock=False)
    act(f, "post", 1, 409, review=req, reference="Proof")
    assert f.free() == 7
    apply(f)
    nonce = key()
    for _ in range(2):
        act(f, "post", 1, review=req, reference="Proof", key=nonce)
    assert f.free() == 9
    assert len(get(f, path(f))["postings"]) == 4


def test_estimate(flow: Flow) -> None:
    f = flow
    s = setup(f)
    prepare(f)
    sale = send(
        f, path(f) + "/receipts", **bill(s, units=3, cash="4000", electronic="1200")
    )["sale"]
    item = {"slug": "black", "sku": "TEA1", "units": 1}
    args: dict[str, Any] = {
        "receipt": sale["id"],
        "returns": [{**item, "units": 2}],
        "replacements": [item],
    }
    apply(f, same=False)
    act(f, "partial", 0, 409, **args)
    apply(f, difference=1500)
    act(f, "partial", 0, 409, **args)
    apply(f, difference=1600)
    estimate = act(f, "partial", **args)["review"]["estimate"]
    assert (
        estimate["refund_cash"] == "1200.00"
        and estimate["refund_electronic"] == "400.00"
    )


def test_delivery_inspection(flow: Flow) -> None:
    f = flow
    addr = fixture(f)
    delivery_rules(f)
    apply(f)
    order = purchase(f, book(f, addr))
    send(
        f,
        f"orders/{order}/returns",
        3,
        key=key(),
        version=0,
        reason="Changed plans",
        kind="cancel",
    )
    move(f, order, 1, "inspect", status=409, restock=True)
    move(f, order, 1, "inspect", restock=True, sealed=True)
    move(f, order, 2, "approve", 1)
    move(f, order, 3, "post", status=422)
    move(f, order, 3, "post", reference="Verified")
    assert f.free() == 9


def test_discounted_exchange(flow: Flow) -> None:
    f = flow
    s = setup(f)
    prepare(f)
    apply(f)
    b = bill(s, units=3, cash=3600, electronic=1200)
    discount = act(f, "discount", shift=s, items=b["items"], amount=300)["id"]
    act(f, "approve", 1, review=discount)
    sale = send(f, path(f) + "/receipts", **b, saving=300, discount=discount)["sale"]
    item = {"slug": "black", "sku": "TEA1", "units": 1}
    review = act(f, "partial", receipt=sale["id"], returns=[item], replacements=[item])[
        "review"
    ]
    assert review["estimate"]["original"] == "1500.00"
    assert review["estimate"]["collect"] == "100.00"
    apply(f, same=False)
    act(f, "approve", 1, 409, review=review["id"])
    assert f.free() == 6


def test_full_and_evidence_switches(flow: Flow) -> None:
    f = flow
    order = checkout(f)
    prepare(f)
    post(f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10)
    pid = send(f, "payments", status=201, order_id=order, key=key(), method="sandbox")[
        "id"
    ]
    send(f, f"payments/{pid}/simulate")
    request = f"payments/{pid}/refunds"
    review = f"outlets/{f.src}/payments/{pid}/review"
    apply(f, full=False)
    send(f, request, 0, 409, key=key(), reason="Balance")
    apply(f, evidence=False)
    r = send(f, request, key=key(), reason="Balance")
    send(f, review, 1, action="approve_refund", refund_id=r["id"], reason="Verified")
    result = send(
        f, review, 1, action="post_refund", refund_id=r["id"], reason="Posted"
    )
    assert result["state"] == "refunded"
