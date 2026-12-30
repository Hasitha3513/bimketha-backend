from datetime import timedelta
from typing import Any
from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_d10 import prepare
from test_delivery_desk import base, move, option, quote
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import ADDRESS, PACK, cart, key, send
from test_payments import get

from app.features.delivery.models import Step
from app.features.inventory.commands import now
from app.features.orders.models import Event

ROUTE = {
    "code": "Z1",
    "first": "250.00",
    "extra": "75.00",
    "earliest": 1,
    "latest": 2,
    "cod": True,
}


def fixture(f: Flow) -> str:
    f.release()
    prepare(f)
    option(f, "zone", "Z1", location="Test lane", capacity=3, rate="100")
    option(f, "courier", "C1", rate="50")
    send(
        f, "cart/line", 3, outlet=f.src, units=2, version=cart(f, 3)["version"], **PACK
    )
    return str(send(f, "addresses", 3, key=key(), **ADDRESS)["id"])


def proposal(**kw: Any) -> dict[str, Any]:
    return {
        "routes": [ROUTE],
        "wording": {"en": "Test", "ta": "Tamil", "si": "Sinhala"},
        **kw,
    }


def apply(f: Flow, ver: int = 0, **kw: Any) -> None:
    url = base(f) + "/policy"
    p = send(f, url, action="propose", terms=proposal(**kw), version=ver, reason="test")
    send(f, url, 1, action="approve", revision=p["id"], reason="review")


def book(f: Flow, addr: str, status: int = 200, **kw: Any) -> Any:
    return send(
        f,
        "quotes",
        3,
        status,
        version=cart(f, 3)["version"],
        key=key(),
        outlet=f.src,
        address_id=addr,
        selected={"zone": "Z1", "cod": True, **kw},
    )


def purchase(f: Flow, q: dict[str, Any]) -> str:
    order = send(f, "orders", 3, 201, key=key(), quote_id=q["id"])["id"]
    send(f, "payments", 3, 409, key=key(), order_id=order, method="sandbox")
    send(f, "payments", 3, 201, key=key(), order_id=order, method="cod")
    return str(order)


def test_review(flow: Flow) -> None:
    f = flow
    addr = fixture(f)
    url = base(f) + "/policy"
    get(f, url, 3, 403)
    draft: dict[str, Any] = {
        "action": "propose",
        "terms": proposal(),
        "version": 0,
        "reason": "test",
    }
    send(f, url, 1, 403, **draft)
    for invalid in (
        {"attempts": 0},
        {"routes": [ROUTE, ROUTE]},
        {"routes": [{**ROUTE, "code": "bad"}]},
        {"routes": [{**ROUTE, "first": -1}]},
    ):
        send(f, url, 0, 422, **{**draft, "terms": proposal(**invalid)})
    old = quote(f, addr)
    p = send(f, url, **draft)
    send(f, url, 0, 409, **draft)
    send(f, url, 0, 403, action="approve", revision=p["id"], reason="Self")
    assert quote(f, addr)["total"] == old["total"]
    send(f, url, 1, action="approve", revision=p["id"], reason="Reviewed")
    send(f, url, 1, 409, action="approve", revision=p["id"], reason="Reviewed")
    send(f, "orders", 3, 409, key=key(), quote_id=old["id"])
    regular = quote(f, addr)
    assert regular["total"] == "3450.00"
    order = send(f, "orders", 3, 201, key=key(), quote_id=regular["id"])["id"]
    send(f, "payments", 3, 409, key=key(), order_id=order, method="cod")
    apply(f, 1, free_from="3200")
    assert get(f, "orders/" + order, 3)["quote"]["total"] == "3450.00"


def test_pricing_and_zones(flow: Flow) -> None:
    f = flow
    addr = fixture(f)
    apply(f, routes=[{**ROUTE, "postal": "12345"}])
    book(f, addr, 409)
    assert (
        get(f, f"delivery-zones?outlet={f.src}&address_id={addr}", 3)["choices"] == []
    )
    apply(f, 1, routes=[{**ROUTE, "cod": False}])
    book(f, addr, 409)
    apply(f, 2, cod_limit="3549.99")
    book(f, addr, 409)
    apply(f, 3, cod_limit="3550", routes=[{**ROUTE, "slots": ["Morning"]}])
    book(f, addr, 409)
    assert book(f, addr, slot="Morning")["total"] == "3550.00"
    apply(f, 4, free_from="3200")
    assert book(f, addr)["total"] == "3300.00"
    apply(f, 5, routes=[])
    quote(f, addr, 409)


def test_attempts(flow: Flow) -> None:
    f = flow
    addr = fixture(f)
    apply(f, attempts=1)
    order = purchase(f, book(f, addr))
    apply(f, 1, attempts=4)
    move(f, order, 0, "assign", courier="C1", tracking="T")
    for i, action in enumerate(["pick", "pack", "dispatch", "fail"], 1):
        move(f, order, i, action)
    move(f, order, 5, "retry", status=409)
    with Session(f.engine) as db:
        assert db.scalar(
            select(Event.id).filter_by(
                order_id=UUID(order), state="Delivery · failed · 5"
            )
        )


def test_evidence_and_deadline(flow: Flow) -> None:
    f = flow
    addr = fixture(f)
    apply(f)
    order = purchase(f, book(f, addr))
    move(f, order, 0, "assign", courier="C1", tracking="T")
    for i, action in enumerate(["pick", "pack", "dispatch"], 1):
        move(f, order, i, action)
    move(f, order, 4, "deliver", cash="3550", proof="Handover")
    url = f"orders/{order}/returns"
    send(f, url, 3, 422, key=key(), version=5, reason="test")
    send(
        f,
        url,
        3,
        key=key(),
        version=5,
        reason="Test",
        kind="damage",
        evidence="photo-ref",
    )
    move(f, order, 6, "reject", 1)
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Step)
            .where(Step.order_id == UUID(order), Step.action == "deliver")
            .values(at=now() - timedelta(days=8))
        )
    send(f, url, 3, 409, key=key(), version=7, reason="Test", evidence="photo-ref")


def test_packed_cancel(flow: Flow) -> None:
    f = flow
    addr = fixture(f)
    apply(f)
    order = purchase(f, book(f, addr))
    move(f, order, 0, "pick")
    move(f, order, 1, "pack")
    send(
        f,
        f"orders/{order}/returns",
        3,
        key=key(),
        version=2,
        reason="Change",
        kind="cancel",
    )
    move(f, order, 3, "authorize", 1)
    move(f, order, 4, "inspect", restock=True)
    move(f, order, 5, "approve", 1)
    move(f, order, 6, "post")
    assert f.free() == 9


def test_started_kg_and_weight_limit(flow: Flow) -> None:
    from decimal import Decimal

    import pytest
    from fastapi import HTTPException

    from app.features.delivery.terms import calculate
    from app.features.governance.delivery import active
    from app.features.orders.schemas import QuoteView, Selections

    f = flow
    addr = fixture(f)
    apply(f, free_from=None, max_kg=2)
    line = QuoteView.model_validate(quote(f, addr)).lines[0]
    with Session(f.engine) as db:
        rev = active(db, f.src)
        assert rev
        for units, price in [(10, 250), (11, 325), (20, 325)]:
            line.units = units
            assert (
                calculate(
                    db,
                    f.src,
                    ADDRESS["address"],
                    Selections(zone="Z1"),
                    "en",
                    [line],
                    Decimal(100000),
                    Decimal(0),
                    rev,
                ).shipping
                == price
            )
        line.units = 21
        with pytest.raises(HTTPException):
            calculate(
                db,
                f.src,
                ADDRESS["address"],
                Selections(zone="Z1"),
                "en",
                [line],
                Decimal(100000),
                Decimal(0),
                rev,
            )
