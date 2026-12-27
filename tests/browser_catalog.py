"""Optional cross-repository test. Requires a disposable DB and built frontend."""

import base64
import hashlib
import socket
import subprocess
from pathlib import Path
from threading import Event, Thread
from time import sleep
from uuid import uuid4

import pytest
import uvicorn
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from test_catalog import CAT, Shop
from test_catalog import shop as shop  # noqa: PLC0414 -- pytest fixture registration
from test_inventory import Flow

from app.core.config import Settings
from app.db.database import build_engine
from app.features.identity import delivery
from app.features.identity.models import Account
from app.main import create_app
from app.workers.notifications import drain


@pytest.mark.parametrize("browser", ["chromium", "firefox", "webkit"])
def test_storefront(
    browser: str, shop: Shop, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    frontend = Path("../BIMKETHA-FRONTEND").resolve()
    key = tmp_path / "key"
    cert = tmp_path / "cert"
    code = tmp_path / "code"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-nodes",
            "-newkey",
            "rsa:2048",
            "-keyout",
            str(key),
            "-out",
            str(cert),
            "-days",
            "1",
            "-subj",
            "/CN=localhost",
        ],
        check=True,
        stderr=subprocess.DEVNULL,
    )
    public = subprocess.check_output(
        ["openssl", "x509", "-in", str(cert), "-pubkey", "-noout"]
    )
    der = subprocess.check_output(
        ["openssl", "pkey", "-pubin", "-outform", "DER"], input=public
    )
    fingerprint = base64.b64encode(hashlib.sha256(der).digest()).decode()
    customer = f"{uuid4()}@example.com"

    def send(config: Settings, email: str, purpose: str, value: str) -> None:
        assert customer == email and purpose == "login"
        code.write_text(value)

    monkeypatch.setattr(delivery, "send", send)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"https://127.0.0.1:{sock.getsockname()[1]}"
        config = Settings(browser_origin=origin)
        engine = build_engine(config)
        with Session(engine) as db, db.begin():
            db.add(Account(name="Shopper", email=customer))
        engine.dispose()
        app = create_app(config)
        app.mount("/", StaticFiles(directory=frontend / "dist"))
        server = uvicorn.Server(
            uvicorn.Config(
                app,
                ssl_keyfile=str(key),
                ssl_certfile=str(cert),
                log_level="error",
                ws="none",
            )
        )
        thread = Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()

        flow = Flow(shop)

        def check(mode: str) -> None:
            subprocess.run(
                [
                    "node",
                    str(Path("tests/browser_catalog.mjs").resolve()),
                    origin,
                    shop.outlet,
                    mode,
                    customer,
                    str(code),
                    flow.code,
                    flow.source,
                    flow.dest,
                    browser,
                    fingerprint if mode == "shelf" else "",
                ],
                input=(
                    " ".join(flow.tokens)
                    if mode in ("partners", "operations", "engagement")
                    else flow.tokens[0]
                    if mode == "pos"
                    else flow.tokens[3] + " " + flow.tokens[2]
                ).encode(),
                cwd=frontend,
                timeout=70,
                check=True,
            )

        try:
            for _ in range(100):
                if server.started:
                    break
                sleep(0.05)
            assert server.started
            assert (
                shop.c.post(shop.cat, json={**CAT, "enabled": False}).status_code == 200
            )
            shop.release()
            check("paused")
            assert shop.c.post(shop.cat, json={**CAT, "version": 1}).status_code == 200
            flow.setup()
            batch = flow.pack()
            flow.post("packaging", "review", batch=batch)
            check("review")
            flow.post("packaging", "release", who=1, batch=batch)
            assert (
                shop.c.post(
                    flow.path("delivery/options", 2),
                    headers=flow.headers(2),
                    json={
                        "key": str(uuid4()),
                        "kind": "site",
                        "code": flow.src,
                        "version": 0,
                        "enabled": True,
                        "name": "North desk",
                        "reason": "Test",
                    },
                ).status_code
                == 200
            )
            assert (
                shop.c.post(
                    flow.path("delivery/options", 0),
                    headers=flow.headers(0),
                    json={
                        "kind": "link",
                        "key": str(uuid4()),
                        "code": flow.dest,
                        "version": 0,
                        "enabled": True,
                        "name": "North desk",
                        "reason": "Test",
                    },
                ).status_code
                == 200
            )
            if browser == "chromium":
                check("shelf")
            check("open")
            check("pos")
            stop = Event()

            def worker() -> None:
                while not stop.wait(0.1):
                    drain(flow.engine, outlet=shop.outlet)

            courier = Thread(target=worker)
            courier.start()
            try:
                check("partners")
            finally:
                stop.set()
                courier.join()
            flow.post("warehouse", "bin", code="B", capacity=1200)
            flow.post(
                "packaging",
                "pack",
                order=flow.order,
                code=uuid4().hex,
                sku="TEA1",
                units=1,
            )
            check("operations")
            check("engagement")
            flow.post("warehouse", "recall_source", who=1, order=flow.order)
            check("recalled")
            assert (
                shop.c.post(
                    shop.product + "/unpublish",
                    json={"version": 2, "reason": "End season"},
                ).status_code
                == 200
            )
            check("withdrawn")
        finally:
            server.should_exit = True
            thread.join(timeout=5)
