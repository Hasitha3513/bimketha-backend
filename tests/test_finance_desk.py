from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select, update
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_controls import launch, quote, staff
from test_delivery import pay
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import handover, reverse
from test_payments import checkout, get
from test_records import approve, base, fields_map, find, ready, step

from app.features.finance.models import FinanceEvent
from app.features.partners.models import Entry


def book(f: Flow) -> str:
    return base(f) + "finance/statements"


def act(f: Flow, action: str, who: int = 0, status: int = 200, **data: Any) -> Any:
    return send(
        f,
        book(f),
        who,
        status,
        **{"action": action, "reason": "Fixture check", "key": key(), **data},
    )


def test_transfer_reconcile(flow: Flow) -> None:
    f = flow
    order = checkout(f)
    fields: dict[str, Any] = {
        "method": "transfer",
        "order_id": order,
        "reference": "SLIP-1",
        "receipt_total": "1",
    }
    send(f, "payments", status=422, key=key(), **fields)
    fields.update(evidence="Test reference")
    p = send(f, "payments", status=201, key=key(), **fields)
    path = base(f) + "payments/" + p["id"] + "/review"
    send(f, path, 1, 409, action="approve", reason="Mismatch")
    send(f, path, 1, action="reject", reason="Mismatch")
    fields.update(receipt_total="3200")
    send(f, "payments", status=409, key=key(), **fields)
    fields.update(reference="SLIP-2")
    p = send(f, "payments", status=201, key=key(), **fields)
    path = base(f) + "payments/" + p["id"] + "/review"
    send(f, path, 0, 403, action="approve", reason="Self")
    send(f, path, 1, action="approve", reason="Verified")

    def post(_: int) -> Any:
        return send(f, path, 1, action="post", reason="Verified")

    with ThreadPoolExecutor(2) as pool:
        assert all(x["state"] == "paid" for x in pool.map(post, range(2)))
    report = get(f, book(f))
    assert (
        len(report["entries"]) == 1
        and report["invoices"][p["id"]]
        == get(f, "payments/" + p["id"] + "/invoice")["id"]
    )
    args = {"target": p["id"], "amount": "3200", "reference": "OTHER"}
    assert not act(f, "match", 1, **args)["details"]["matched"]
    args.update(reference="SLIP-2")
    assert act(f, "match", 1, **args)["details"]["matched"]
    act(f, "match", 1, 409, **args)
    act(f, "close", status=409)
    assert {x["kind"] for x in get(f, base(f) + "finance")["cases"]} == {
        "receipt_mismatch",
        "bank_mismatch",
    }


@pytest.mark.parametrize("returned", [True, False])
def test_credit(flow: Flow, returned: bool) -> None:
    f = flow
    f.release()
    launch(f)
    q = quote(f)
    order = send(f, "orders", status=201, key=key(), quote_id=q["id"])["id"]
    p = pay(f, order)
    path = "payments/" + p + "/refunds"
    review = base(f) + "payments/" + p + "/review"
    send(f, path, status=409, key=key(), line=0, units=2, reason="All")
    for partial in (True, False):
        if not partial and returned:
            handover(f, order)
            assert get(f, book(f))["totals"]["Income"] == "1500.00"
            reverse(f, order)
            with Session(f.engine) as db:
                assert sorted(
                    db.scalars(select(Entry.amount).filter_by(source=UUID(order)))
                ) == [-15, 15]
            break
        data: dict[str, Any] = {"key": key(), "reason": "Test credit"}
        if partial:
            data.update(line=0, units=1)
        r = send(f, path, **data)
        assert Decimal(r["amount"]) == 1500
        send(
            f,
            review,
            1,
            action="approve_refund",
            reason="Test credit",
            refund_id=r["id"],
        )
        for _ in range(2):
            send(f, review, 1, action="post_refund", reason="Credit", refund_id=r["id"])
        if partial:
            assert f.free() == 8
            assert staff(f)["redemptions"][0]["net"] == "1500.00"
    assert f.free() == 9
    report = get(f, book(f))
    assert (
        Decimal(report["totals"]["Assets"]) == Decimal(report["totals"]["Income"]) == 0
    )
    assert len([x for x in report["entries"] if x["credit"] == "sandbox_clearing"]) == 2


def test_close(flow: Flow) -> None:
    f = flow
    get(f, book(f), 2, 403)
    r = ready(
        f, "13-004", **fields_map({"Debit account": "Bank", "Credit account": "Equity"})
    )
    j = find(f, step(f, r, "apply")["result"])
    approve(f, j)
    s = get(f, book(f))
    assert Decimal(s["totals"]["CashFlow"]) > 0
    act(f, "correct", status=409, target=j["id"])
    for action in ("close", "correct"):
        payload = {"target": j["id"]} if action == "correct" else {}
        target = act(f, action, **payload)["id"]
        act(f, "approve", status=403, target=target)
        act(f, "post", status=409, target=target)
        act(f, "approve", 1, target=target)
        k = key()
        result = act(f, "post", target=target, key=k)
        assert result == act(f, "post", target=target, key=k)
        act(f, "post", status=409, target=target)
    s = get(f, book(f))
    assert s["closed"] and s["entries"][-1]["reversal_of"] == j["id"]
    assert Decimal(s["totals"]["Assets"]) == Decimal(s["totals"]["Equity"]) == 0
    with pytest.raises(DBAPIError), Session(f.engine) as db, db.begin():
        db.execute(
            update(FinanceEvent)
            .where(FinanceEvent.outlet == f.src)
            .values(action="edit")
        )


def test_close_changed_since_approval(flow: Flow) -> None:
    f = flow
    order = checkout(f)
    p = pay(f, order)
    target = act(f, "close")["id"]
    act(f, "approve", 1, target=target)
    r = send(f, "payments/" + p + "/refunds", key=key(), reason="Changed")
    for action in ("approve_refund", "post_refund"):
        send(
            f,
            base(f) + "payments/" + p + "/review",
            1,
            action=action,
            refund_id=r["id"],
            reason="Changed",
        )
    act(f, "post", status=409, target=target)
    assert get(f, book(f))["closed"] is None
