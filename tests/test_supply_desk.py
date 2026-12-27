from concurrent.futures import ThreadPoolExecutor
from typing import Any

import pytest
from sqlalchemy import delete
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_delivery import pay, step
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import ADDRESS, key, prepare, send
from test_payments import get
from test_pos import bill, path, setup

from app.features.inventory.commands import today
from app.features.warehouse.models import SupplyEntry

D = "warehouse/desk"


def test_quotes_and_returns(flow: Flow) -> None:
    f = flow
    data: dict[str, Any] = {
        "request": "REQ",
        "reference": "Q1",
        "supplier": f.vendor,
        "cost": "230",
        "grams": 800,
        "slug": "black",
        "valid_until": "2097-01-01",
    }
    quote = f.post(D, "offer", **data)
    f.post(D, "offer", status=409, **data)
    f.post(D, "offer", status=409, **{**data, "reference": "Q2", "grams": 500})
    second = f.post(D, "offer", **{**data, "reference": "Q2", "cost": "210"})
    f.post(D, "award", status=403, offer=quote, reference="PO2")
    f.post(D, "award", 2, 404, offer=quote, reference="PO2")
    token = key()

    def award(_: int) -> str:
        return f.post(D, "award", 1, offer=second, reference="PO2", key=token)

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(award, range(2))
    assert a == b
    f.post(D, "award", 1, 409, offer=quote, reference="PO3")
    assert (
        next(p for p in f.get("warehouse")["purchases"] if p["id"] == a)["cost"]
        == "210.00"
    )
    receipt: dict[str, Any] = {
        "order": a,
        "bin": "A",
        "expiry": "2098-01-01",
        "code": key(),
    }
    f.post("warehouse", "receive", **receipt)
    f.post("warehouse", "receive", status=409, **receipt)
    f.post("warehouse", "reject_receipt", 1, order=a)
    f.post(D, "return_bulk", order=a, grams=500)
    f.post(D, "return_bulk", status=409, order=a, grams=301)
    f.post(D, "return_bulk", order=a, grams=300)
    f.post(D, "return_bulk", status=409, order=a, grams=1)
    assert (
        next(p for p in f.get("warehouse")["purchases"] if p["id"] == a)["returned_g"]
        == 800
    )


def test_run(flow: Flow) -> None:
    f = flow
    batch = f.pack()
    f.post(D, "return_bulk", status=409, order=f.order, grams=171)
    f.post(D, "return_bulk", order=f.order, grams=170)
    url = f"outlets/{f.src}/packaging/schedule"
    slot: dict[str, Any] = {
        "reason": "Fixture",
        "version": 0,
        "worker": get(f, "auth/me", 3)["id"],
        "batch": batch,
        "day": str(today()),
        "start_minute": 10,
        "end_minute": 70,
        "machine": "M1",
    }
    send(f, url, key=key(), **slot)
    f.post(D, "labour", 3, 409, batch=batch, version=1, minutes=61, hourly=500)
    f.post(D, "labour", 3, batch=batch, version=1, minutes=45, hourly=500)
    f.post(D, "labour", 3, 409, batch=batch, version=1, minutes=10, hourly=500)
    send(f, url, status=409, key=key(), **{**slot, "version": 1})
    assert f.get(D)["history"][-1]["details"]["cost"] == "375.00"
    f.post("packaging", "cancel_pack", status=409, batch=batch)
    f.post("packaging", "review", batch=batch)
    f.post("packaging", "release", 1, batch=batch)
    token = key()
    for _ in range(2):
        f.post(D, "label", batch=batch, copies=9, layout="standard", key=token)
    assert len(f.get(D)["history"]) == 3
    assert set(f.c.get(f.passport).json()) == {
        "code",
        "sku",
        "source",
        "size_g",
        "expiry",
        "blocked",
        "recalled",
    }
    f.post("inventory", "damage", batch=batch, units=2)
    version = f.get("inventory")["stock"][0]["version"]
    count = f.post("inventory", "count", batch=batch, counted=8, version=version)
    f.post("inventory", "approve_count", 1, allocation=count)
    assert f.get(D)["balances"] == [
        {
            "batch": batch,
            "receipts": 9,
            "issues": 2,
            "adjustments": 1,
            "closing": 8,
            "matches": True,
        }
    ]
    f.post("warehouse", "recall_source", 1, order=f.order)
    f.post(D, "label", status=409, batch=batch, copies=1, layout="compact")
    assert f.c.get(f.passport).json()["blocked"]
    with pytest.raises(DBAPIError), Session(f.engine) as db, db.begin():
        db.execute(delete(SupplyEntry).where(SupplyEntry.outlet == f.src))


def test_recall_dispatch_and_till(flow: Flow) -> None:
    f = flow
    shift = setup(f)
    addr = send(f, "addresses", key=key(), **ADDRESS)
    order = send(
        f, "orders", status=201, key=key(), quote_id=prepare(f, address_id=addr["id"])
    )["id"]
    pay(f, order)
    send(
        f,
        f"outlets/{f.src}/delivery/options",
        kind="courier",
        code="fast",
        name="Fast",
        rate="20",
        key=key(),
        enabled=True,
        version=0,
        reason="Setup",
    )
    step(f, order, 0, "assign", courier="fast", tracking="T1")
    step(f, order, 1, "pick")
    step(f, order, 2, "pack")
    f.post("warehouse", "recall_source", 1, order=f.order)
    step(f, order, 3, "dispatch", status=409)
    send(f, path(f) + "/receipts", status=409, **bill(shift))
    assert f.free() == 0
