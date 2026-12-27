from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.features.governance.bootstrap import provision
from app.features.identity import delivery
from app.main import create_app

NAME = {"en": "Tea", "si": "තේ", "ta": "தேயிலை"}
WHY = {"reason": "Catalogue fixture"}
CAT = {"version": 0, "name": NAME, "enabled": True, **WHY}
SALE: dict[str, Any] = {
    "label": NAME,
    "kind": "percent",
    "amount": 20,
    "starts": "2020-01-01T00:00:00Z",
    "ends": "2099-01-01T00:00:00Z",
}
PACK = {"sku": "TEA1", "price": "2000", "unit": "g", "size": 100, "offers": [SALE]}
DRAFT = {
    "version": 0,
    "category": "tea",
    "name": NAME,
    "description": NAME,
    "media": ["/media/1.jpeg"],
    "packs": [PACK],
    **WHY,
}


class Shop:
    def __init__(self, c: TestClient, outlet: str):
        self.c = c
        self.outlet = outlet
        self.admin = f"/api/v1/outlets/{outlet}/catalog"
        self.cat = self.admin + "/categories/tea"
        self.product = self.admin + "/products/black"
        self.public = "/api/v1/products"
        self.params = {"outlet": outlet}

    def release(self, slug: str = "black", **changes: Any) -> None:
        url = self.admin + "/products/" + slug
        r = self.c.post(url, json={**DRAFT, **changes})
        assert r.status_code == 200, r.text
        assert (
            self.c.post(
                url + "/publish", json={"version": r.json()["version"], **WHY}
            ).status_code
            == 200
        )


@pytest.fixture
def shop(monkeypatch: pytest.MonkeyPatch) -> Iterator[Shop]:
    mailbox: list[str] = []

    def send(settings: Settings, email: str, purpose: str, code: str) -> None:
        mailbox.append(code)

    monkeypatch.setattr(delivery, "send", send)
    origin = "https://localhost:5173"
    with TestClient(
        create_app(Settings(browser_origin=origin)),
        base_url=origin,
        headers={"Origin": origin, "X-Bimketha-CSRF": "1"},
    ) as c:

        def register() -> str:
            email = f"{uuid4()}@example.com"
            c.cookies.clear()
            assert (
                c.post(
                    "/api/v1/auth/challenge",
                    json={"email": email, "purpose": "register", "name": "Tester"},
                ).status_code
                == 202
            )
            return str(
                c.post(
                    "/api/v1/auth/verify", json={"email": email, "code": mailbox.pop()}
                ).json()["id"]
            )

        s = Shop(c, uuid4().hex)
        editor = register()
        cookie = c.cookies["__Host-bimketha"]
        manager = register()
        expiry = datetime.now(UTC) + timedelta(days=1)
        with Session(c.app.state.engine) as db, db.begin():  # type: ignore[attr-defined]
            provision(db, UUID(manager), s.outlet, expiry + timedelta(days=1))
        assert (
            c.post(
                f"/api/v1/outlets/{s.outlet}/staff",
                json={
                    "account": editor,
                    "expires": expiry.isoformat(),
                    "role": "editor",
                    **WHY,
                },
            ).status_code
            == 201
        )
        c.cookies.clear()
        c.cookies.set("__Host-bimketha", cookie)
        yield s


def test_publication_and_saved_path(shop: Shop) -> None:
    s = shop
    c = s.c
    detail = s.public + "/black"
    assert c.post(s.cat, json={**CAT, "enabled": False}).status_code == 200
    s.release()
    assert c.get(detail, params=s.params).status_code == 404
    assert not c.get(s.public, params=s.params).json()["items"]
    assert c.post(s.cat, json={**CAT, "version": 1}).status_code == 200
    assert c.get(detail, params=s.params).status_code == 200
    assert (
        c.post(s.cat, json={**CAT, "version": 2, "enabled": False}).status_code == 200
    )
    assert c.get(detail, params=s.params).status_code == 404
    assert c.post(s.cat, json={**CAT, "version": 3}).status_code == 200
    assert (
        c.post(s.product + "/unpublish", json={"version": 2, **WHY}).status_code == 200
    )
    assert c.get(detail, params=s.params).status_code == 404
    assert c.get(s.admin.removesuffix("catalog") + "audit").status_code == 403


def test_draft_isolation_and_conflict(shop: Shop) -> None:
    s = shop
    c = s.c
    c.post(s.cat, json=CAT)
    assert c.post(s.product, json=DRAFT).status_code == 200
    assert c.get(s.public + "/black", params=s.params).status_code == 404
    assert c.post(s.product, json=DRAFT).status_code == 409
    assert c.post(s.product + "/publish", json={**WHY, "version": 1}).status_code == 200
    assert (
        c.post(
            s.product, json={**DRAFT, "version": 2, "name": {**NAME, "en": "Private"}}
        ).status_code
        == 200
    )
    assert c.get(s.product).json()["name"]["en"] == "Private"
    assert c.get(s.public + "/black", params=s.params).json()["name"] == "Tea"
    assert c.post(s.product + "/publish", json={**WHY, "version": 2}).status_code == 409
    assert c.post(s.product + "/publish", json={**WHY, "version": 3}).status_code == 200
    assert c.get(s.public + "/black", params=s.params).json()["name"] == "Private"


def test_packs_and_prices(shop: Shop) -> None:
    s = shop
    c = s.c
    c.post(s.cat, json=CAT)
    extra = {
        **PACK,
        "sku": "TEA2",
        "size": 200,
        "price": "2501",
        "offers": [SALE, {**SALE, "amount": 600, "kind": "fixed"}],
    }
    s.release(packs=[PACK, extra])
    for authenticated in (True, False):
        if not authenticated:
            c.cookies.clear()
        item = c.get(s.public, params=s.params).json()["items"][0]
        assert item == c.get(s.public + "/black", params=s.params).json()
        assert [p["price"] for p in item["packs"]] == ["1600", "1901"]
        assert item["packs"][0]["original"] == "2000"


def test_filter_search_window_and_pages(shop: Shop) -> None:
    s = shop
    c = s.c
    c.post(s.cat, json=CAT)
    s.release()
    s.release("green")
    s.release("expired", ends="2020-01-01T00:00:00Z")
    s.release("future", starts="2099-01-01T00:00:00Z")
    params = {**s.params, "q": "තේ", "locale": "ta", "category": "tea", "limit": "1"}
    page = c.get(s.public, params=params).json()
    assert page["items"][0]["name"] == NAME["ta"]
    assert page["next_cursor"] == "black"
    last = c.get(s.public, params={**params, "cursor": "black"}).json()
    assert last["items"][0]["slug"] == "green" and last["next_cursor"] is None
    assert c.get(s.public + "/expired", params=s.params).status_code == 404
    assert not c.get(s.public, params={**params, "q": "%"}).json()["items"]
    assert not c.get(s.public, params={**params, "category": "other"}).json()["items"]


def test_outlet_and_role_denial(shop: Shop) -> None:
    s = shop
    c = s.c
    c.post(s.cat, json=CAT)
    s.release()
    assert c.get(s.public + "/black", params={"outlet": "other"}).status_code == 404
    assert c.post(s.product.replace(s.outlet, "other"), json=DRAFT).status_code == 403
    assert c.get(s.product.replace(s.outlet, "other")).status_code == 403
    c.cookies.clear()
    assert c.post(s.product, json=DRAFT).status_code == 401


def test_invalid_inputs(shop: Shop) -> None:
    cases: list[dict[str, Any]] = [
        {"media": ["/media/../secret.png"]},
        {"packs": [PACK, PACK]},
        {"packs": [{**PACK, "price": "1.23"}]},
        {"packs": [{**PACK, "offers": [{**SALE, "amount": 100}]}]},
        {"starts": SALE["ends"], "ends": SALE["starts"]},
    ]
    for changes in cases:
        assert shop.c.post(shop.product, json={**DRAFT, **changes}).status_code == 422


def test_offer_window_rounding_and_ties() -> None:
    from decimal import Decimal

    from app.features.catalog.domain import priced
    from app.features.catalog.models import Pack

    start = datetime.fromisoformat(SALE["starts"])
    end = datetime.fromisoformat(SALE["ends"])
    pack = Pack(
        sku="TEA",
        size=1,
        unit="kg",
        price=Decimal(105),
        offers=[
            {**SALE, "amount": 10},
            {**SALE, "kind": "fixed", "amount": 11, "label": {**NAME, "en": "Second"}},
            {**SALE, "amount": 50, "enabled": False},
        ],
    )
    assert priced(pack, "en", start - timedelta(seconds=1)).price == 105
    assert priced(pack, "en", start).price == 94
    assert priced(pack, "en", start).promotion == "Tea"
    assert priced(pack, "en", end).price == 105


def test_concurrent_publication(shop: Shop) -> None:
    from concurrent.futures import ThreadPoolExecutor

    assert shop.c.post(shop.cat, json=CAT).status_code == 200
    assert shop.c.post(shop.product, json=DRAFT).status_code == 200

    def publish(_: int) -> int:
        return shop.c.post(
            shop.product + "/publish", json={**WHY, "version": 1}
        ).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(publish, range(2))) == [200, 409]


def test_catalog_editor_links_and_offers(shop: Shop) -> None:
    c = shop.c
    c.post(shop.cat, json=CAT).raise_for_status()
    shop.release()
    path = shop.admin + "/aliases/old-tea"
    data = {"slug": "black", **WHY}
    assert c.post(path, json=data).status_code == 200
    assert c.post(path, json=data).status_code == 409
    assert c.post(shop.admin + "/products/old-tea", json=DRAFT).status_code == 409
    assert (
        c.post(
            shop.admin + "/aliases/other", json={**data, "slug": "old-tea"}
        ).status_code
        == 404
    )
    assert c.get(shop.admin + "/products").json()[0]["version"] == 2
    for locale in ("en", "si", "ta"):
        query = {**shop.params, "locale": locale}
        item = c.get(shop.public + "/old-tea", params=query).json()
        assert item["slug"] == "black" and item["name"] == NAME[locale]
        assert c.get("/api/v1/offers", params={**query, "q": NAME[locale]}).json()[
            "items"
        ] == [item]
        for section in ("offers", "shop"):
            for prefix in ("", f"/{locale}"):
                target = c.get(f"{prefix}/{section}/", follow_redirects=False)
                expected = locale if prefix else "en"
                assert target.headers["location"] == f"/?{section}=1&locale={expected}"
        redirect = c.get(
            f"/{locale}/product/old-tea/?outlet={shop.outlet}&next=https://other.invalid",
            follow_redirects=False,
        )
        assert (
            redirect.status_code == 307
            and redirect.headers["location"]
            == f"/?outlet={shop.outlet}&product=old-tea&locale={locale}"
        )
    assert (
        c.post(
            shop.product,
            json={**DRAFT, "version": 2, "packs": [{**PACK, "offers": []}]},
        ).status_code
        == 200
    )
    revisions = c.get(shop.product + "/history").json()
    assert [r["version"] for r in revisions] == [3, 1]
    assert (
        c.post(shop.product + "/publish", json={"version": 3, **WHY}).status_code == 200
    )
    assert not c.get("/api/v1/offers", params=shop.params).json()["items"]
    assert c.post(shop.product, json=revisions[-1]["draft"]).status_code == 409
    assert (
        c.post(shop.product + "/unpublish", json={"version": 4, **WHY}).status_code
        == 200
    )
    assert c.get(shop.public + "/old-tea", params=shop.params).status_code == 404
    c.cookies.clear()
    assert c.get(shop.product + "/history").status_code == 401


def test_catalog_asset_visibility(shop: Shop) -> None:
    import base64
    from io import BytesIO

    from PIL import Image

    c = shop.c
    c.post(shop.cat, json=CAT).raise_for_status()
    upload = shop.admin + "/assets"
    assert c.post(upload, json={**WHY, "image": "bm90IGFuIGltYWdl"}).status_code == 422
    buffer = BytesIO()
    Image.new("RGB", (8, 8), "green").save(buffer, format="PNG")
    data = {**WHY, "image": base64.b64encode(buffer.getvalue()).decode()}
    path = c.post(upload, json=data).json()["path"]
    assert c.post(upload, json=data).json()["path"] == path
    asset = path.removeprefix("/media/upload-").removesuffix(".webp")
    public = f"/api/v1/assets/{shop.outlet}/{asset}"
    assert c.get(upload + "/" + asset).status_code == 200
    assert (
        c.post(
            shop.product,
            json={**DRAFT, "media": ["/media/upload-" + uuid4().hex + ".webp"]},
        ).status_code
        == 422
    )
    assert c.post(shop.product, json={**DRAFT, "media": [path]}).status_code == 200
    assert c.get(public).status_code == 404
    assert (
        c.post(shop.product + "/publish", json={"version": 1, **WHY}).status_code == 200
    )
    response = c.get(public)
    assert response.headers["content-type"] == "image/webp"
    assert Image.open(BytesIO(response.content)).size == (8, 8)
    assert c.get(f"/api/v1/assets/other/{asset}").status_code == 404
    assert (
        c.post(shop.cat, json={**CAT, "enabled": False, "version": 1}).status_code
        == 200
    )
    assert c.get(public).status_code == 404
