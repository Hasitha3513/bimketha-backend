from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID

from sqlalchemy.orm import Session
from test_catalog import DRAFT, NAME, PACK, SALE
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import activate, mine
from test_payments import get
from test_pos import bill, setup

from app.features.catalog.domain import priced
from app.features.catalog.models import Pack
from app.features.governance.models import Grant
from app.features.inventory.commands import now, today


def test_offer_boundaries() -> None:
    end = datetime.fromisoformat(SALE["ends"])
    deal: dict[str, Any] = {
        **SALE,
        "kind": "fixed",
        "amount": 350,
        "label": {**NAME, "en": "Second"},
    }
    pack = Pack(sku="TEA", size=1, unit="kg", price=Decimal(1500), offers=[SALE, deal])
    last = end - timedelta(milliseconds=1)
    assert priced(pack, "en", last).price == 1150
    assert priced(pack, "en", end).price == 1500
    deal["enabled"] = False
    assert priced(pack, "en", last).price == 1200


def test_scope_switch(flow: Flow) -> None:
    f = flow
    activate(f, "agent", rate=5)
    item: dict[str, Any] = {"outlet": f.src, "slug": "black", "sku": "TEA1"}
    send(f, "cart/line", 2, version=0, units=2, **item)
    send(f, "saved", 2, saved=True, **item)
    for who in (2, 3, 2):
        assert bool(get(f, "cart?outlet=" + f.src, who)["items"]) == (who == 2)
        assert bool(get(f, "saved?outlet=" + f.src, who)) == (who == 2)
        assert bool(mine(f, who)["agreements"]) == (who == 2)


def test_variant_sale(flow: Flow) -> None:
    f = flow
    shift = setup(f)
    assert (
        f.c.post(
            f.shop.product, json={**DRAFT, "version": 2, "packs": [PACK, PACK]}
        ).status_code
        == 422
    )
    f.shop.release(version=2, packs=[PACK, {**PACK, "sku": "TEA2"}])

    def units() -> list[int]:
        return [
            p["available"]
            for p in f.c.get(f.shop.public + "/black", params=f.shop.params).json()[
                "packs"
            ]
        ]

    assert units() == [9, 0]
    batch = f.post("packaging", "pack", order=f.order, code=key(), sku="TEA2", units=1)
    f.post("packaging", "review", batch=batch)
    f.post("packaging", "release", 1, batch=batch)
    assert units() == [9, 1]
    b = bill(shift, 1, cash="1600")
    b["items"][0]["sku"] = "TEA2"
    send(f, f"outlets/{f.src}/pos/receipts", **b)
    assert units() == [9, 0]


def test_bin_capacity(flow: Flow) -> None:
    f = flow
    path = f"outlets/{f.src}/warehouse/relocate"
    f.post("warehouse", "bin", code="B", capacity=1700)
    po = f.post(
        "warehouse",
        "order",
        reference="PO2",
        supplier=f.vendor,
        slug="black",
        grams=500,
        cost="200",
    )
    f.post("warehouse", "receive", order=po, code=key(), bin="B", expiry="2098-01-02")
    f.post("warehouse", "bin", code="C", capacity=1199)
    f.pack()
    send(
        f,
        path,
        status=409,
        order=f.order,
        source_bin="A",
        destination_bin="C",
        reason="move",
        key=key(),
    )
    nonce = key()
    for _ in range(2):
        assert (
            send(
                f,
                path,
                order=f.order,
                source_bin="A",
                destination_bin="B",
                key=nonce,
                reason="move",
            )["state"]
            == "relocated"
        )
    send(
        f,
        path,
        status=409,
        order=f.order,
        source_bin="A",
        destination_bin="B",
        key=key(),
        reason="move",
    )
    assert {p["bin"] for p in f.get("warehouse")["purchases"]} == {"B"}


def test_machine_and_staff(flow: Flow) -> None:
    f = flow
    path = f"outlets/{f.src}/packaging/schedule"
    first, second = [
        f.post("packaging", "pack", order=f.order, code=key(), sku="TEA1", units=2)
        for _ in range(2)
    ]
    w1, w2 = [get(f, "auth/me", i)["id"] for i in (3, 2)]
    with Session(f.engine) as db, db.begin():
        db.add(
            Grant(
                outlet=f.src,
                account=UUID(w2),
                role="warehouse",
                expires=now() + timedelta(days=3),
            )
        )

    def book(
        batch: str,
        worker: str,
        machine: str,
        start: int,
        version: int = 0,
        status: int = 200,
    ) -> Any:
        return send(
            f,
            path,
            status=status,
            key=key(),
            reason="test",
            batch=batch,
            worker=worker,
            machine=machine,
            day=str(today()),
            start_minute=start,
            end_minute=start + 10,
            version=version,
        )

    book(first, w1, "M1", 10)
    book(second, w2, "m1", 19, status=409)
    book(second, w1, "M2", 19, status=409)
    book(first, w1, "M1", 20, 1)
    book(first, w1, "M1", 30, 1, 409)
    assert get(f, path)[0]["version"] == 2
    f.post("packaging", "cancel_pack", batch=first)
    book(second, w1, "M1", 20)
    assert [s["batch"] for s in get(f, path)] == [second]


def test_slot_race(flow: Flow) -> None:
    f = flow
    path = f.path("packaging/schedule", 0)
    worker = get(f, "auth/me", 3)["id"]
    batches = [
        f.post("packaging", "pack", order=f.order, code=key(), sku="TEA1", units=2)
        for _ in range(2)
    ]

    def book(batch: str) -> int:
        return f.c.post(
            path,
            headers=f.headers(0),
            json={
                "key": key(),
                "reason": "Demo",
                "batch": batch,
                "day": str(today()),
                "worker": worker,
                "machine": "M1",
                "start_minute": 0,
                "end_minute": 30,
                "version": 0,
            },
        ).status_code

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(book, batches)) == [200, 409]


def test_approved_rate_restore(flow: Flow) -> None:
    from test_orders import prepare

    f = flow
    f.release()
    order = send(f, "orders", status=201, quote_id=prepare(f, units=1), key=key())
    path = f"outlets/{f.src}/policies/rates"
    old = '{"rate":5,"zone":"Asia/Colombo"}'
    changed = '{"rate":9,"zone":"UTC"}'
    for version, content in enumerate([old, changed, old]):
        row = send(
            f,
            path,
            status=201,
            version=version,
            content=content,
            reason="Historical check",
        )
        review = path + "/" + row["id"] + "/approve"
        send(f, review, 0, 403, reason="self")
        send(f, review, 1, reason="independent")
        send(f, review, 1, 409, reason="repeat")
    assert [r["content"] for r in get(f, path)] == [old, changed, old]
    assert get(f, "orders/" + order["id"])["quote"] == order["quote"]
