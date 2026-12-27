from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import update
from sqlalchemy.orm import Session
from test_catalog import CAT, Shop
from test_catalog import shop as shop  # noqa: PLC0414

from app.features.governance.models import Grant
from app.features.identity.models import Account, BrowserSession
from app.features.identity.service import digest
from app.features.inventory.models import Allocation

W = "warehouse"
P = "packaging"
I = "inventory"


class Flow:
    def __init__(self, shop: Shop):
        self.shop = shop
        self.c = shop.c
        self.src = shop.outlet
        self.dest = uuid4().hex
        self.engine = self.c.app.state.engine  # type: ignore[attr-defined]
        self.tokens = [uuid4().hex for _ in range(4)]
        with Session(self.engine) as db, db.begin():
            for token, role, outlet in zip(
                self.tokens,
                ["manager", "reviewer", "manager", "warehouse"],
                [self.src, self.src, self.dest, self.src],
                strict=True,
            ):
                user = Account(name="Staff", email=f"{uuid4()}@example.com")
                db.add(user)
                db.flush()
                expires = datetime.now(UTC) + timedelta(days=2)
                db.add_all(
                    [
                        BrowserSession(
                            digest=digest(token), account=user.id, expires=expires
                        ),
                        Grant(
                            outlet=outlet, role=role, account=user.id, expires=expires
                        ),
                    ]
                )
        self.code = "PACK-" + uuid4().hex.upper()
        self.source = "BULK-" + uuid4().hex.upper()
        self.passport = "/api/v1/passport/" + self.code

    def path(self, area: str, who: int) -> str:
        return f"/api/v1/outlets/{self.dest if who == 2 else self.src}/{area}"

    def headers(self, who: int) -> dict[str, str]:
        return {"cookie": "__Host-bimketha=" + self.tokens[who]}

    def post(
        self, area: str, action: str, who: int = 0, status: int = 200, **kwargs: Any
    ) -> str:
        response = self.c.post(
            self.path(area, who),
            headers=self.headers(who),
            json={"action": action, "key": str(uuid4()), "reason": "Test", **kwargs},
        )
        assert response.status_code == status, (action, response.text)
        return str(response.json()["id"]) if status == 200 else ""

    def get(self, area: str, who: int = 0) -> Any:
        r = self.c.get(self.path(area, who), headers=self.headers(who))
        assert r.status_code == 200, r.text
        return r.json()

    def free(self, dest: bool = False) -> int:
        r = self.c.get(
            "/api/v1/products/black", params={"outlet": self.dest if dest else self.src}
        )
        return int(r.json()["packs"][0]["available"])

    def setup(self) -> None:
        self.post(W, "bin", code="A", capacity=2000)
        self.vendor = self.post(W, "supplier", name="Vendor", contact="Sample")
        self.order = self.post(
            W,
            "order",
            reference="PO-1",
            supplier=self.vendor,
            slug="black",
            grams=1200,
            cost="2400",
        )
        self.receipt: dict[str, Any] = {
            "order": self.order,
            "code": self.source,
            "bin": "A",
            "expiry": "2098-06-01",
            "key": str(uuid4()),
        }
        self.post(W, "receive", **self.receipt)
        self.post(W, "approve_receipt", who=1, order=self.order)
        self.post(W, "materials", pouches=12)

    def pack(self) -> str:
        return self.post(
            P,
            "pack",
            order=self.order,
            sku="TEA1",
            units=9,
            rejects=1,
            waste=30,
            code=self.code,
        )

    def release(self) -> str:
        batch = self.pack()
        self.post(P, "review", batch=batch)
        self.post(P, "release", who=1, batch=batch)
        return batch


@pytest.fixture
def flow(shop: Shop) -> Flow:
    shop.c.post(shop.cat, json=CAT)
    shop.release()
    f = Flow(shop)
    f.setup()
    return f


def test_receipt_and_qc(flow: Flow) -> None:
    f = flow
    assert f.post(W, "receive", **f.receipt) == f.order
    f.post(W, "receive", status=409, **{**f.receipt, "bin": "B"})
    f.post(W, "receive", status=409, **{**f.receipt, "key": str(uuid4())})
    assert len(f.get(W)["purchases"]) == 1
    b = f.pack()
    assert f.get(W)["purchases"][0]["remaining"] == 170
    assert f.get(W)["pouches"] == 2
    assert f.get(P)[0]["used_g"] == 1030
    f.post(P, "release", who=1, batch=b, status=409)
    f.post(P, "review", batch=b)
    assert f.free() == 0 and f.c.get(f.passport).status_code == 404
    f.post(P, "release", batch=b, status=403)
    f.post(P, "release", batch=b, who=1)
    f.post(P, "release", batch=b, who=1, status=409)
    assert f.free() == 9
    trace = f.c.get(f.passport.lower()).json()
    assert trace["source"] == f.source and trace["expiry"] == "2098-06-01"
    assert "cost" not in trace and "contact" not in trace


def test_capacity_permissions_and_cancel(flow: Flow) -> None:
    f = flow
    assert f.c.get(f.path(W, 0)).status_code == 403
    assert f.c.get(f.path(I, 0), headers=f.headers(2)).status_code == 403
    f.post(W, "materials", who=1, pouches=1, status=403)
    po = f.post(
        W,
        "order",
        who=3,
        reference="PO-2",
        supplier=f.vendor,
        slug="black",
        grams=801,
        cost="10",
    )
    f.post(
        W,
        "receive",
        order=po,
        bin="A",
        expiry="2098-01-01",
        code=uuid4().hex,
        status=409,
    )
    b = f.pack()
    f.post(P, "cancel_pack", batch=b)
    f.post(P, "cancel_pack", batch=b, status=409)
    warehouse = f.get(W)
    assert warehouse["pouches"] == 12
    assert {r["id"]: (r["state"], r["remaining"]) for r in warehouse["purchases"]} == {
        f.order: ("available", 1200),
        po: ("ordered", 0),
    }
    f.post(P, "pack", order=f.order, sku="TEA1", units=13, code=uuid4().hex, status=409)


def test_counts_and_damage(flow: Flow) -> None:
    f = flow
    b = f.release()

    def count(units: int) -> str:
        return f.post(
            I, "count", batch=b, version=f.get(I)["stock"][0]["version"], counted=units
        )

    minus = count(7)
    stale = count(10)
    f.post(I, "approve_count", allocation=minus, status=403)
    f.post(I, "approve_count", who=1, allocation=minus)
    f.post(I, "approve_count", who=1, allocation=stale, status=409)
    f.post(I, "approve_count", who=1, allocation=count(8))
    assert f.free() == 8
    d = f.post(I, "damage", batch=b, units=7)
    assert f.free() == 1
    f.post(I, "reserve", slug="black", sku="TEA1", units=2, status=409)
    f.post(I, "return_damage", allocation=d)
    f.post(I, "receive_damage", allocation=d)
    assert f.free() == 1
    f.post(I, "release_damage", who=1, allocation=d)
    f.post(I, "release_damage", who=1, allocation=d, status=409)
    assert f.free() == 8
    assert sum(m["delta"] for m in f.get(I)["movements"]) == 8


def test_transfer_recall_and_hold(flow: Flow) -> None:
    f = flow
    b = f.release()
    original = f.c.cookies["__Host-bimketha"]
    f.c.cookies.clear()
    f.c.cookies.set("__Host-bimketha", f.tokens[2])
    dest = Shop(f.c, f.dest)
    f.c.post(dest.cat, json=CAT)
    dest.release()
    f.c.cookies.clear()
    f.c.cookies.set("__Host-bimketha", original)
    transfer = f.post(I, "transfer", batch=b, units=5, destination=f.dest, quote="3000")
    assert f.free() == 4
    f.post(I, "dispatch", allocation=transfer, status=409)
    f.post(I, "accept", who=2, allocation=transfer)
    f.post(I, "dispatch", allocation=transfer)
    f.post(I, "receive_transfer", who=2, allocation=transfer)
    f.post(I, "receive_transfer", who=2, allocation=transfer, status=409)
    assert f.free(True) == 5 and f.get(I, 2)["stock"][0]["code"] == f.code
    f.post(P, "hold", batch=b)
    assert f.free() == f.free(True) == 0
    f.post(I, "damage", batch=b, units=5, status=409)
    f.post(P, "recall", who=1, batch=b)
    f.post(P, "lift_hold", who=1, batch=b)
    assert f.free() == f.free(True) == 0 and f.c.get(f.passport).json()["recalled"]
    f.post(I, "reserve", who=2, slug="black", sku="TEA1", units=1, status=409)


def test_last_pack_race_and_expiry(flow: Flow) -> None:
    f = flow
    f.release()

    def attempt(who: int) -> int:
        r = f.c.post(
            f.path(I, who),
            headers=f.headers(who),
            json={
                "action": "reserve",
                "key": str(uuid4()),
                "slug": "black",
                "sku": "TEA1",
                "units": 9,
                "reason": "race",
            },
        )
        return r.status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(attempt, [0, 3])) == [200, 409]
    assert f.free() == 0
    group = f.get(I)["allocations"][0]["group_id"]
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Allocation)
            .where(Allocation.outlet == f.src)
            .values(expires=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert f.free() == 9
    f.post(I, "consume", group=group, status=409)
    active = f.post(I, "reserve", slug="black", sku="TEA1", units=7)
    f.post(I, "consume", group=active)
    assert f.free() == 2


def test_source_recall_blocks_existing_reservation(flow: Flow) -> None:
    f = flow
    f.release()
    group = f.post(I, "reserve", slug="black", sku="TEA1", units=1)
    f.post(W, "recall_source", order=f.order, who=1)
    f.post(I, "consume", group=group, status=409)
    f.post(I, "cancel_reservation", group=group)
    assert f.free() == 0 and f.c.get(f.passport).json()["blocked"]


def test_fefo_and_atomic_shortage(flow: Flow) -> None:
    f = flow
    later = f.release()
    po = f.post(
        W,
        "order",
        reference="PO-2",
        supplier=f.vendor,
        slug="black",
        grams=200,
        cost="350",
    )
    f.post(W, "receive", order=po, bin="A", expiry="2097-05-10", code=uuid4().hex)
    f.post(W, "approve_receipt", order=po, status=403)
    f.post(W, "approve_receipt", order=po, who=1)
    early = f.post(P, "pack", order=po, sku="TEA1", units=2, code=uuid4().hex)
    f.post(P, "review", batch=early)
    f.post(P, "release", batch=early, who=1)
    f.post(I, "reserve", slug="black", sku="TEA1", units=12, status=409)
    assert f.free() == 11 and f.get(I)["allocations"] == []
    group = f.post(I, "reserve", slug="black", sku="TEA1", units=4)
    assert {a["batch"]: a["units"] for a in f.get(I)["allocations"]} == {
        early: 2,
        later: 2,
    }
    f.post(P, "hold", batch=early)
    f.post(I, "consume", group=group, status=409)
    assert all(a["state"] == "reserved" for a in f.get(I)["allocations"])
    f.post(I, "cancel_reservation", group=group)
    f.post(P, "lift_hold", batch=early, who=1)
    assert f.free() == 11


def test_hold_damage_and_rejected_receipt(flow: Flow) -> None:
    f = flow
    b = f.release()
    f.post(P, "hold", batch=b)
    f.post(I, "reserve", slug="black", sku="TEA1", units=10, status=409)
    f.post(P, "lift_hold", who=1, batch=b)
    f.post(I, "damage", batch=b, units=1)
    assert f.free() == 8 and f.get(I)["stock"][0]["code"] == f.code
    po = f.post(
        W,
        "order",
        reference="PO-R",
        supplier=f.vendor,
        slug="black",
        grams=400,
        cost="350",
    )
    f.post(
        W,
        "receive",
        order=po,
        bin="A",
        expiry="2000-01-01",
        code=uuid4().hex,
        status=409,
    )
    f.post(W, "receive", order=po, bin="A", expiry="2097-01-01", code=uuid4().hex)
    f.post(W, "reject_receipt", order=po, who=1)
    f.post(P, "pack", order=po, sku="TEA1", units=1, code=uuid4().hex, status=409)
    f.post(W, "return_supplier", order=po)


def test_expired_lots_and_variant_isolation(
    flow: Flow, monkeypatch: pytest.MonkeyPatch
) -> None:
    from datetime import date

    from test_catalog import DRAFT, PACK

    f = flow
    f.release()
    r = f.c.post(
        f.shop.product,
        json={**DRAFT, "version": 2, "packs": [PACK, {**PACK, "sku": "TEA2"}]},
    )
    assert r.status_code == 200
    assert (
        f.c.post(
            f.shop.product + "/publish", json={"reason": "Variant", "version": 3}
        ).status_code
        == 200
    )

    def available() -> list[int]:
        return [
            p["available"]
            for p in f.c.get(f.shop.public + "/black", params=f.shop.params).json()[
                "packs"
            ]
        ]

    assert available() == [9, 0]
    f.post(I, "reserve", slug="black", sku="TEA2", units=1, status=409)
    for path in ("inventory.repository", "inventory.availability", "packaging.service"):
        monkeypatch.setattr("app.features." + path + ".today", lambda: date(2098, 6, 2))
    assert available() == [0, 0]
    assert f.c.get(f.passport).json()["blocked"]
    f.post(I, "reserve", slug="black", sku="TEA1", units=1, status=409)
