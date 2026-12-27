from concurrent.futures import ThreadPoolExecutor
from typing import Any
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import CAT
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_payments import get

from app.features.catalog.imports import COLUMNS
from app.features.catalog.models import CatalogImportEvent
from app.features.governance.models import Grant

HEADER = ",".join(COLUMNS) + "\r\n"
A = 'ceylon,tea,TEA2,100,g,1250,/media/2.jpeg,Tea,තේ,தேயிலை,"A, B",තේ,தேயிலை'
B = A.replace("ceylon", "green").replace("TEA2", "TEA3")
FILE = HEADER + A + "\n" + B


def path(f: Flow) -> str:
    return f"outlets/{f.src}/catalog/imports"


def submit(f: Flow) -> str:
    data = send(
        f,
        path(f),
        action="submit",
        version=0,
        key=key(),
        reason="Demo",
        source={"csv_text": FILE},
    )
    return str(data["history"][0]["batch"])


def act(
    f: Flow,
    batch: str,
    action: str,
    version: int,
    who: int = 0,
    status: int = 200,
    token: str | None = None,
) -> Any:
    return send(
        f,
        path(f),
        who,
        status,
        key=token or key(),
        batch=batch,
        version=version,
        action=action,
        reason="Demo",
    )


def test_validate(flow: Flow) -> None:
    f = flow
    p = path(f)
    for invalid in [
        "wrong",
        HEADER,
        HEADER + "bad",
        HEADER + '"unclosed',
        HEADER + A + "\n" + A,
        HEADER + A.replace("TEA2", "TEA1"),
        HEADER + A.replace("1250", "-1"),
        HEADER + A.replace("tea,", "missing,"),
        HEADER + A.replace("ceylon", "black"),
        HEADER + A + "\n" + B.replace("TEA3", "TEA2"),
    ]:
        assert send(f, p + "/preview", csv_text=invalid)["errors"]
        send(
            f,
            p,
            status=422,
            action="submit",
            version=0,
            key=key(),
            reason="Demo",
            source={"csv_text": invalid},
        )
    result = send(f, p + "/preview", csv_text="\ufeff" + FILE)
    assert (
        not result["errors"]
        and result["rows"][0]["draft"]["description"]["en"] == "A, B"
    )
    assert not get(f, p)["batches"]
    get(f, p.replace("imports", "products/ceylon"), status=404)


def test_import(flow: Flow) -> None:
    f = flow
    p = path(f)
    batch = submit(f)
    act(f, batch, "approve", 1, status=403)
    act(f, batch, "apply", 1, status=409)
    get(f, p, 2, 403)
    get(f, p.replace(f.src, f.dest) + "/" + batch, 2, 404)
    act(f, batch, "approve", 1, 1)
    act(f, batch, "apply", 2, 1, 403)
    token = key()
    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(lambda _: act(f, batch, "apply", 2, token=token), range(2))
    assert a == b == get(f, p + "/" + batch)
    assert len(a["drafts"]) == 2 and all(not d["published"] for d in a["drafts"])
    assert get(f, p)["batches"][0]["action"] == "apply"
    act(f, batch, "withdraw", 2, status=409, token=token)
    act(f, batch, "apply", 2, status=409)
    for slug in ("ceylon", "green"):
        assert get(f, p.replace("imports", "products/" + slug))["version"] == 1
        assert (
            f.c.get(f.shop.public + "/" + slug, params=f.shop.params).status_code == 404
        )
    with Session(f.engine) as db:
        row = db.scalars(
            select(CatalogImportEvent).where(CatalogImportEvent.batch == UUID(batch))
        ).first()
        assert row
        row.reason = "changed"
        with pytest.raises(DBAPIError):
            db.flush()


def test_stale_import(flow: Flow) -> None:
    f = flow
    batch = submit(f)
    act(f, batch, "approve", 1, 1)
    assert (
        f.c.post(f.shop.cat, json={**CAT, "version": 1, "enabled": False}).status_code
        == 200
    )
    act(f, batch, "apply", 2, status=409)
    act(f, batch, "withdraw", 2)
    batch = submit(f)
    act(f, batch, "reject", 1, 1)
    act(f, batch, "apply", 2, status=409)
    batch = submit(f)
    act(f, batch, "approve", 1, 1)
    with Session(f.engine) as db, db.begin():
        grant = db.scalars(
            select(Grant).where(Grant.outlet == f.src, Grant.role == "reviewer")
        ).one()
        grant.revoked = True
    act(f, batch, "apply", 2, status=403)
    get(f, path(f).replace("imports", "products/ceylon"), status=404)


def test_duplicate_after_review(flow: Flow) -> None:
    f = flow
    batch = submit(f)
    act(f, batch, "approve", 1, 1)
    f.shop.release("green")
    act(f, batch, "apply", 2, status=409)
    get(f, path(f).replace("imports", "products/ceylon"), status=404)


def test_reconciliation_rollback(flow: Flow, monkeypatch: pytest.MonkeyPatch) -> None:
    f = flow
    batch = submit(f)
    act(f, batch, "approve", 1, 1)
    with monkeypatch.context() as patch:
        patch.setattr(
            "app.features.catalog.repository.packs",
            lambda db, ids: {},
        )
        act(f, batch, "apply", 2, status=409)
    for slug in ("ceylon", "green"):
        get(f, path(f).replace("imports", "products/" + slug), status=404)
    assert len(act(f, batch, "apply", 2)["drafts"]) == 2
