from typing import Any

from test_catalog import shop as shop  # noqa: PLC0414
from test_d10 import prepare
from test_d10_boundaries import change, post
from test_inventory import Flow, P, W
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_orders import prepare as quote
from test_payments import get

E = {
    "manufactured": "2024-01-02",
    "origin": "Hill estate",
    "supplier_record": "verified-doc",
    "origin_rights": "rights-file",
    "category": "retail",
}


def url(f: Flow) -> str:
    return f"outlets/{f.src}/provenance-policy"


def policy(f: Flow, **rules: object) -> None:
    u = url(f)
    row = send(
        f, u, action="propose", version=get(f, u)["version"], rules=rules, reason="Test"
    )
    send(f, u, 0, 403, action="approve", revision=row["id"], reason="Own")
    send(f, u, 1, action="approve", revision=row["id"], reason="Test")


def pack(f: Flow, status: int = 200, **extra: Any) -> str:
    return f.post(
        P,
        "pack",
        status=status,
        order=f.order,
        units=3,
        sku="TEA1",
        evidence={**E, **extra},
    )


def init(f: Flow) -> None:
    prepare(f)
    post(f, change(f, "super_admin"), 0, 204, kind="elevation", version=0, minutes=10)


def test_trace(flow: Flow) -> None:
    f = flow
    init(f)
    policy(f)
    f.post(P, "pack", status=422, order=f.order, code="MANUAL", sku="TEA1", units=1)
    first = pack(f)
    code = next(b["code"] for b in f.get(P) if b["id"] == first)
    assert code.endswith("-20240102-00001")
    path = "/api/v1/passport/" + code
    f.post(P, "review", batch=first)
    f.post(P, "release", 0, 403, batch=first, inspection="QC")
    f.post(P, "release", 1, 422, batch=first)
    assert f.c.get(path).status_code == 404 and f.free() == 0
    f.post(P, "release", 1, batch=first, inspection="QC")
    assert f.free() == 3
    public = f.c.get(path).json()
    assert (
        public["origin"] == E["origin"]
        and public["product"] == "black"
        and public["manufactured"] == E["manufactured"]
    )
    assert (
        not {"supplier_record", "origin_rights", "source", "qc", "reviewer"}
        & public.keys()
    )
    order = send(f, "orders", status=201, key=key(), quote_id=quote(f))
    assert f.get(P)[0]["affected"][0]["reference"] == order["id"]
    policy(f, dates=False, origin=False)
    f.post(W, "recall_source", 1, order=f.order)
    trace = f.c.get(path).json()
    assert trace["recalled"] and trace["blocked"] and f.free() == 0
    assert not {"origin", "manufactured", "expiry"} & trace.keys()


def test_samples(flow: Flow) -> None:
    f = flow
    init(f)
    policy(f)
    pack(f, 409, category="sample")
    policy(f, samples=True)
    b = pack(f, category="sample")
    pack(f, 409)
    f.post(P, "review", batch=b)
    f.post(P, "release", 1, 409, batch=b, inspection="QC")
    f.post(P, "reject", 1, batch=b, inspection="Samples only")
    assert f.free() == 0


def test_rights_and_stale(flow: Flow) -> None:
    f = flow
    init(f)
    send(f, url(f), 1, 403, action="propose", version=0, rules={}, reason="Test")
    policy(f, certificate=True)
    send(f, url(f), 0, 409, action="propose", version=0, rules={}, reason="Stale")
    pack(f, 422)
    pack(f, 422, certificate="paper")
    docs: dict[str, Any] = {"certificate": "paper", "certificate_rights": "permit"}
    pack(f, 422, manufactured="2099-01-01", **docs)
    b = pack(f, **docs)
    pack(f, **docs)
    assert any(row["code"].endswith("00002") for row in f.get(P))
    f.post(P, "review", batch=b)
    policy(f, release=False)
    f.post(P, "release", 1, 409, batch=b, inspection="QC")
    policy(f, dates=False, origin=False)
    f.post(P, "release", 1, batch=b, inspection="QC")
    policy(f)
    code = next(row["code"] for row in f.get(P) if row["id"] == b)
    assert "origin" not in f.c.get("/api/v1/passport/" + code).json()


def test_old_run_and_replay(flow: Flow) -> None:
    f = flow
    nonce = key()
    old = f.post(P, "pack", key=nonce, order=f.order, sku="TEA1", code=f.code, units=1)
    init(f)
    policy(f)
    assert (
        f.post(P, "pack", key=nonce, order=f.order, sku="TEA1", code=f.code, units=1)
        == old
    )
    f.post(P, "review", batch=old)
    f.post(P, "release", 1, 409, batch=old, inspection="Missing")
    f.post(P, "reject", 1, batch=old)
    assert f.free() == 0
    request = key()
    fields: dict[str, Any] = {
        "key": request,
        "order": f.order,
        "sku": "TEA1",
        "evidence": E,
        "units": 1,
    }
    batch = f.post(P, "pack", **fields)
    assert f.post(P, "pack", **fields) == batch
    f.post(P, "pack", status=409, **{**fields, "units": 2})
    assert len(f.get(P)) == 2
