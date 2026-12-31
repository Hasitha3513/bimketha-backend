"""Optional cross-repository test. Requires a disposable DB and built frontend."""

import base64
import hashlib
import json
import os
import socket
import subprocess
from collections.abc import Callable
from pathlib import Path
from threading import Event, Thread
from time import sleep
from uuid import uuid4

import pytest
import uvicorn
from fastapi.staticfiles import StaticFiles
from screen_proofs import verify
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import CAT, Shop
from test_catalog import shop as shop  # noqa: PLC0414 -- pytest fixture registration
from test_d10 import prepare
from test_delivery_desk import option
from test_inventory import Flow

from app.core.config import Settings
from app.db.database import build_engine
from app.features.engagement.models import Entry
from app.features.governance.models import Audit
from app.features.identity import delivery
from app.features.identity.models import Account, BrowserSession
from app.features.identity.service import digest
from app.features.orders.models import Event as OrderEvent
from app.features.orders.models import MailAttempt, MailJob, Order, Quote
from app.features.packaging.models import Batch
from app.features.records.models import Revision, WorkspaceRecord
from app.features.warehouse.models import SupplyEntry
from app.main import create_app
from app.workers.notifications import drain


@pytest.mark.parametrize(
    ("browser", "item"),
    [
        pytest.param("chromium", -35, id="d14"),
        pytest.param("chromium", -34, id="d13"),
        pytest.param("chromium", -33, id="d12"),
        pytest.param("chromium", -32, id="d01"),
        pytest.param("chromium", -31, id="d02"),
        pytest.param("chromium", -30, id="d03"),
        pytest.param("chromium", -29, id="d04"),
        pytest.param("chromium", -28, id="d05"),
        pytest.param("chromium", -27, id="d07"),
        pytest.param("chromium", -26, id="d09"),
        pytest.param("chromium", -25, id="exchange"),
        pytest.param("chromium", -24, id="d08"),
        pytest.param("chromium", -23, id="d06"),
        pytest.param("chromium", -22, id="d11"),
        pytest.param("chromium", -21, id="d10"),
        pytest.param("chromium", -20, id="coverage"),
        pytest.param("chromium", -19, id="observations"),
        pytest.param("chromium", -18, id="scenarios"),
        pytest.param("chromium", -17, id="evidence"),
        pytest.param("chromium", -16, id="stage-i"),
        pytest.param("chromium", -15, id="stage-f"),
        pytest.param("chromium", -14, id="stage-e"),
        pytest.param("firefox", -14, id="stage-e-firefox"),
        pytest.param("webkit", -14, id="stage-e-webkit"),
        pytest.param("chromium", -13, id="followups"),
        pytest.param("chromium", -12, id="stage-d"),
        pytest.param("chromium", -11, id="stage-c"),
        pytest.param("chromium", -10, id="stage-b"),
        pytest.param("chromium", -9, id="stage-a"),
        pytest.param("chromium", -8, id="information"),
        pytest.param("firefox", -8, id="information-firefox"),
        pytest.param("webkit", -8, id="information-webkit"),
        pytest.param("chromium", -7, id="collections"),
        pytest.param("chromium", -6, id="rewards"),
        pytest.param("chromium", -5, id="club"),
        pytest.param("chromium", -4, id="workspaces"),
        pytest.param("chromium", -3, id="network"),
        pytest.param("chromium", -2, id="register"),
        pytest.param("chromium", -1, id="delivery"),
        ("chromium", None),
        ("firefox", None),
        ("webkit", None),
        ("chromium", 0),
        ("chromium", 1),
    ],
)
def test_storefront(
    browser: str,
    item: int | None,
    shop: Shop,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    record_testsuite_property: Callable[[str, object], None],
) -> None:
    frontend = Path(os.getenv("FRONTEND_DIR", "../BIMKETHA-FRONTEND")).resolve()
    key = tmp_path / "key"
    cert = tmp_path / "cert"
    code = tmp_path / "code"
    subprocess.run(
        [
            "openssl",
            "req",
            "-x509",
            "-addext",
            "subjectAltName=IP:127.0.0.1",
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
        assert email.endswith("@example.com") and purpose in (
            "login",
            "register",
            "recover",
            "link",
        )
        code.write_text(value)

    monkeypatch.setattr(delivery, "send", send)

    def sms(config: Settings, phone: str, value: str) -> None:
        assert phone.startswith("+1")
        code.write_text(value)

    monkeypatch.setattr(delivery, "sms", sms)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        origin = f"https://127.0.0.1:{sock.getsockname()[1]}"
        config = Settings(browser_origin=origin)
        engine = build_engine(config)
        with Session(engine) as db, db.begin():
            db.add(Account(name="Shopper", email=customer))
            db.add(Account(name="Recovered", email="recover-" + customer))
        engine.dispose()
        app = create_app(config)
        api_build = os.getenv("BIMKETHA_API_BUILD") == "1"
        output = "dist-api" if api_build else "dist"
        app.mount("/", StaticFiles(directory=frontend / output, html=True))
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

        linked_cases: list[dict[str, object]] = []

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
                    fingerprint if browser == "chromium" else "",
                    json.dumps(product) if item is not None and item >= 0 else "",
                ],
                input=(
                    json.dumps([flow.tokens, linked_cases])
                    if mode
                    in (
                        "stage_c",
                        "stage_d",
                        "followups",
                        "stage_f",
                        "stage_i",
                        "scenarios",
                        "coverage",
                        "observations",
                        "evidence",
                    )
                    else " ".join(flow.tokens)
                    if mode
                    in (
                        "d10",
                        "d14",
                        "d13",
                        "d12",
                        "d01",
                        "d02",
                        "d03",
                        "d04",
                        "d05",
                        "d07",
                        "d09",
                        "exchange",
                        "d08",
                        "d06",
                        "d11",
                        "partners",
                        "operations",
                        "engagement",
                        "project",
                        "import",
                        "manage",
                        "members",
                        "checkout",
                        "finance",
                        "deliverydesk",
                        "network",
                        "workspaces",
                        "club",
                        "stage_a",
                        "stage_b",
                        "earned",
                        "reversed",
                        "silver",
                        "gold",
                        "downgrade",
                        "register",
                        "supply",
                    )
                    else flow.tokens[0]
                    if mode in ("pos", "identity")
                    else flow.tokens[3] + " " + flow.tokens[2]
                ).encode(),
                cwd=frontend,
                timeout=900
                if mode
                in (
                    "workspaces",
                    "stage_c",
                    "stage_d",
                    "followups",
                    "stage_f",
                    "stage_i",
                    "scenarios",
                    "observations",
                    "evidence",
                )
                else 240
                if mode == "stage_b"
                else 90,
                check=True,
            )
            if api_build:
                verify(flow, mode, customer)

        try:
            for _ in range(100):
                if server.started:
                    break
                sleep(0.05)
            assert server.started
            if item == -35:
                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                from test_d14 import start as trade_account

                trade_account(flow)
                check("d14")
                return
            if item == -34:
                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                from test_d13 import policy as referral_policy
                from test_partners import activate, handover, sale

                flow.release()
                partner = activate(flow, "referrer")
                prepare(flow)
                referral_policy(flow)
                handover(flow, sale(flow, partner))
                check("d13")
                return
            if item == -33:
                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                flow.release()
                prepare(flow)
                check("d12")
                return
            if item == -32:
                from test_d01 import close as bonus_close
                from test_d01 import register as bonus_setup

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                _, agent_code = bonus_setup(flow)
                flow.tokens.append(agent_code)
                bonus_close(monkeypatch)
                check("d01")
                return
            if item == -31:
                from test_d02 import fixture as royalty_setup
                from test_d05 import advance as close_month

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                royalty_setup(flow)
                close_month(monkeypatch)
                check("d02")
                return
            if item == -30:
                from test_d05 import init as tax_admin
                from test_pos import setup as tax_shift

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                tax_shift(flow)
                tax_admin(flow)
                check("d03")
                return
            if item == -29:
                from test_d04 import fixture as payout_setup
                from test_d04 import friday
                from test_partners import handover as payout_delivery
                from test_partners import sale as payout_sale

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                agent_code = payout_setup(flow)
                payout_delivery(flow, payout_sale(flow, agent_code))
                friday(monkeypatch)
                check("d04")
                return
            if item == -28:
                from test_d05 import advance, init
                from test_orders import send as place
                from test_partners import activate
                from test_pos import bill, setup
                from test_pos import path as pos_path

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                shift = setup(flow)
                activate(flow, "franchise", rate=5)
                place(flow, pos_path(flow) + "/receipts", **bill(shift))
                init(flow)
                advance(monkeypatch)
                check("d05")
                return
            if item == -27:
                from test_d10_boundaries import change
                from test_d10_boundaries import post as elevate

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                prepare(flow)
                elevate(
                    flow,
                    change(flow, "super_admin"),
                    0,
                    204,
                    kind="elevation",
                    version=0,
                    minutes=10,
                )
                check("d07")
                assert flow.free() == 0
                return
            if item in (-26, -25, -24, -23, -22):
                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                flow.release()
                prepare(flow)
                if item == -26:
                    check("d09")
                    assert flow.free() == 8
                elif item == -25:
                    check("exchange")
                    assert flow.free() == 7
                elif item == -24:
                    check("d08")
                    assert flow.free() == 9
                elif item == -23:
                    option(
                        flow, "zone", "Z1", location="River", capacity=20, rate="125"
                    )
                    check("d06")
                else:
                    check("d11")
                return
            if item == -21:
                flow.post("warehouse", "bin", code="A", capacity=1200)
                prepare(flow)
                check("d10")
                return
            if api_build and item is None and browser == "chromium":
                with Session(flow.engine) as db, db.begin():
                    manager = db.get(BrowserSession, digest(flow.tokens[0]))
                    assert manager
                    db.add(
                        BrowserSession(
                            digest=digest(uuid4().hex),
                            account=manager.account,
                            expires=manager.expires,
                            device="Other device",
                        )
                    )
                check("identity")
            if item == -20:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_commercial import SAMPLE, apply, plan, write
                from test_notifications import failed_notice
                from test_partners import activate, owner
                from test_payments import get

                from app.features.orders.models import NoticeRetry

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                activate(flow, "agent", rate=5)
                partner_id = owner(flow)
                rule = apply(
                    flow,
                    "D01",
                    plan("D01", "percent", rate=5, scope="agent", target=partner_id),
                )
                frozen = write(
                    flow,
                    "D01",
                    "freeze",
                    4,
                    target=rule["id"],
                    period_start="2026-05-01",
                    subject=partner_id,
                    sample=SAMPLE,
                )
                assert frozen["calculation"]["amount"] == "60.00"
                path, event, recipient = failed_notice(flow)
                with Session(flow.engine) as db, db.begin():
                    db.get_one(Account, recipient).active = True
                    order_id = db.get_one(OrderEvent, event).order_id
                linked_cases = [{"order": str(order_id), "event": str(event)}]
                check("coverage")
                with Session(flow.engine) as db:
                    receipt = db.scalars(
                        select(NoticeRetry).filter_by(event=event)
                    ).one()
                    assert (
                        receipt.actor == recipient
                        and receipt.reason == "Recipient restored"
                    )
                assert get(flow, path + "/failed") == []
                assert drain(flow.engine, 2, flow.src) == 1
                assert [r["order_id"] for r in get(flow, path)] == [str(order_id)]
                assert drain(flow.engine, 2, flow.src) == 0
                return
            if item in (-19, -18, -17, -16):
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_stage_i import cases as period_cases

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                if item == -19:
                    from test_observations import cases as observation_cases

                    from scripts.observation_adapter import deliver

                    def via_https(payload: dict[str, object]) -> dict[str, str]:
                        config.observation_keys = (
                            flow.c.app.state.config.observation_keys  # type: ignore[attr-defined]
                        )
                        scope = f"{flow.src}/{payload['code']}/{payload['provider']}"
                        return deliver(
                            origin,
                            config.observation_keys[scope].get_secret_value(),
                            json.dumps(payload).encode(),
                            str(cert),
                        )

                    linked_cases = observation_cases(flow, adapter=via_https)
                    check("observations")
                elif item == -18:
                    from test_scenarios import cases as scenario_cases

                    linked_cases = scenario_cases(flow)
                    check("scenarios")
                elif item == -17:
                    from test_evidence import cases as evidence_cases

                    linked_cases = evidence_cases(flow)
                    check("evidence")
                else:
                    linked_cases = period_cases(flow)
                    check("stage_i")
                with Session(flow.engine) as db:
                    matches = {
                        r.code: r
                        for r in db.scalars(
                            select(WorkspaceRecord).filter_by(outlet=flow.src)
                        )
                        if r.source and r.state == "approved"
                    }
                    assert len(matches) == ({-19: 10, -18: 29, -17: 30, -16: 41}[item])
                    for case in linked_cases:
                        saved = matches[str(case["code"])]
                        assert not saved.result and saved.source == case["source"]
                        assert (
                            saved.options == case["options"]
                            and saved.fields == case["fields"]
                        )
                return
            if item == -15:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_stage_f import linked

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                linked_cases = linked(flow)
                check("stage_f")
                with Session(flow.engine) as db:
                    outcomes = {
                        r.code: r
                        for r in db.scalars(
                            select(WorkspaceRecord).filter_by(outlet=flow.src)
                        )
                    }
                    assert len(outcomes) == len(linked_cases) == 28
                    for d in linked_cases:
                        row = outcomes[str(d["code"])]
                        assert row.source == d["source"] and row.state == "approved"
                        assert row.fields == d["fields"] and not row.result
                return
            if item == -13:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_followups import cases as action_cases
                from test_followups import persisted as verify_actions

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                linked_cases = action_cases(flow)
                check("followups")
                verify_actions(flow)
                return
            if item == -12:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_stage_d import cases as manual_cases
                from test_stage_d import persisted as verify_manual

                linked_cases = manual_cases(flow)
                check("stage_d")
                verify_manual(flow, linked_cases)
                return
            if item == -11:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_stage_c import cases
                from test_stage_c import persisted as verify_links

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                linked_cases = cases(flow)
                check("stage_c")
                verify_links(flow, linked_cases)
                return
            if item == -10:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_stage_b import persisted, submissions

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                reviews = submissions(flow)
                monkeypatch.setenv(
                    "REVIEW_CASES",
                    json.dumps(
                        [
                            {k: r[k] for k in ("id", "code", "assessment", "evidence")}
                            for r in reviews
                        ]
                    ),
                )
                check("stage_b")
                persisted(flow, reviews)
                return
            if item == -9:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_records import approve as approve_item
                from test_records import post as apply_item
                from test_stage_a import PERIOD, asset, hire, journal, quotation

                from app.features.governance.models import Grant
                from app.features.records.models import WorkItem

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                quotation(flow, "05-031")
                quotation(flow, "10-005")
                hire(flow)
                asset(flow)
                apply_item(flow, "13-012", PERIOD)
                approve_item(flow, journal(flow, PERIOD))
                check("stage_a")
                with Session(flow.engine) as db:
                    items = list(
                        db.scalars(select(WorkItem).filter_by(outlet=flow.src))
                    )
                    assert (
                        len(
                            [
                                r
                                for r in items
                                if r.kind == "quote"
                                and r.state == "received"
                                and r.recipient
                            ]
                        )
                        == 2
                    )
                    assert any(
                        r.kind == "depreciation"
                        and r.state == "posted"
                        and str(r.amount) == "3.33"
                        for r in items
                    )
                    employee = next(r for r in items if r.kind == "employee")
                    assert any(
                        str(g.account) == employee.details["account"] and g.revoked
                        for g in db.scalars(select(Grant).filter_by(outlet=flow.src))
                    )
                return
            if item == -14:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_engagement import cmd, publish

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                flow.release()

                def theme(value: str, base: int) -> dict[str, object]:
                    return dict(
                        cmd(
                            flow,
                            "page",
                            slug="seasonal-theme",
                            title="Season",
                            body=value,
                            locale="en",
                            base=base,
                        )
                    )

                publish(flow, theme("festive", 0))
                publish(
                    flow,
                    cmd(
                        flow,
                        "page",
                        slug="agent-example",
                        title="Example",
                        body="7",
                        locale="en",
                        base=0,
                    ),
                )
                pending = theme("classic", 1)
                check("stage_e")
                with Session(flow.engine) as db:
                    order, quote = db.execute(
                        select(Order, Quote).join(Quote).where(Quote.outlet == flow.src)
                    ).one()
                    assert order.state == "pending" and quote.total == 4700
                    assert (
                        len(quote.lines) == 1
                        and quote.lines[0]["sku"] == "TEA1"
                        and quote.lines[0]["units"] == 2
                    )
                    assert quote.options and quote.options["packaging"] == "1500.00"
                    gift = quote.options["selected"]["gift"]
                    assert (
                        gift["quantity"] == 2 and gift["recipient"] == "Test recipient"
                    )
                    assert gift["ribbon"] == "Ocean" and gift["kind"] == "hamper"
                assert flow.free() == 7
                publish(flow, pending)
                check("classic")
                publish(flow, theme("festive", 2))
                check("restored")
                return
            if item == -8:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_engagement import cmd, publish

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                flow.release()
                from test_orders import send as command

                def counter(f: Flow, town: str) -> str:
                    site = command(
                        f,
                        f"outlets/{f.dest}/delivery/options",
                        2,
                        kind="site",
                        code=f.src,
                        name=town,
                        key=str(uuid4()),
                        enabled=True,
                        version=0,
                        reason="Test site",
                    )
                    command(
                        f,
                        f"outlets/{f.src}/delivery/options",
                        kind="link",
                        code=f.dest,
                        name=town,
                        key=str(uuid4()),
                        enabled=True,
                        version=0,
                        reason="Test link",
                    )
                    return "outlet-" + str(site["id"])

                for slug, title, body, language in [
                    ("story-01", "Harvest", "Hand-picked leaves", "en"),
                    ("story-02", "Packing", "Packed at source", "en"),
                    (
                        counter(flow, "Galle"),
                        "Galle",
                        "Harbour Road · 09:00–17:00",
                        "en",
                    ),
                    (counter(Flow(shop), "Kandy"), "Kandy", "Hill Road · Closed", "en"),
                    ("academy", "Tea academy", "Learn to brew", "en"),
                    ("academy", "තේ පාසල", "තේ හදමු", "si"),
                    ("academy", "தேநீர் பயிற்சி", "தேநீர் தயாரிப்போம்", "ta"),
                    ("faq-brew", "How to brew?", "Steep for three minutes", "en"),
                    ("faq-old", "Old", "Withdrawn answer", "en"),
                    ("contact", "Contact us", "Ask the store", "en"),
                    ("privacy", "Privacy", "First approved policy", "en"),
                    ("terms", "Terms", "Sample conditions", "en"),
                    ("refund", "Refund policy", "Sample refund rules", "en"),
                    ("shipping", "Shipping policy", "Sample shipping rules", "en"),
                ]:
                    published = publish(
                        flow,
                        cmd(
                            flow,
                            "page",
                            slug=slug,
                            title=title,
                            body=body,
                            locale=language,
                            base=0,
                        ),
                    )
                    if slug == "faq-old":
                        cmd(flow, "unpublish", published)
                cmd(
                    flow,
                    "page",
                    slug="faq-private",
                    title="Private draft",
                    body="Hidden",
                    locale="en",
                    base=0,
                )
                updated = cmd(
                    flow,
                    "page",
                    slug="privacy",
                    title="Privacy",
                    body="Second approved policy",
                    locale="en",
                    base=1,
                )
                check("information")
                assert flow.free() == 9
                command(
                    flow,
                    f"outlets/{flow.src}/delivery/options",
                    kind="link",
                    code=flow.dest,
                    name="Galle",
                    key=str(uuid4()),
                    enabled=False,
                    version=1,
                    reason="Disable link",
                )
                publish(flow, updated)
                check("replacement")
                return
            if item == -7:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_catalog import PACK

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                for slug, title in [
                    ("pepper", "Black pepper"),
                    ("cinnamon", "Cinnamon"),
                    ("gifts", "Gift box"),
                ]:
                    names = dict.fromkeys(("en", "si", "ta"), title)
                    shop.c.post(
                        shop.admin + "/categories/" + slug, json={**CAT, "name": names}
                    ).raise_for_status()
                    shop.release(
                        slug,
                        category=slug,
                        name=names,
                        packs=[{**PACK, "sku": slug.upper() + "1"}],
                    )
                check("collections")
                return
            if item == -6:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from decimal import Decimal

                from test_partners import activate, handover, reverse, sale

                from app.features.partners import rewards

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                flow.release()
                referral = activate(flow, "referrer")
                purchase = sale(flow, referral)
                handover(flow, purchase)
                check("earned")
                reverse(flow, purchase)
                check("reversed")
                for label, points in [("silver", 250), ("gold", 750)]:
                    source = uuid4()
                    with Session(flow.engine) as db, db.begin():
                        member = db.get_one(BrowserSession, digest(flow.tokens[2]))
                        rewards.append(
                            db,
                            flow.src,
                            member.account,
                            source,
                            "loyalty",
                            Decimal(points),
                            1,
                        )
                    check(label)
                with Session(flow.engine) as db, db.begin():
                    rewards.reverse(db, flow.src, source)
                check("downgrade")
                return
            if item == -5:
                if not api_build:
                    pytest.skip("Requires API storefront")
                from test_engagement import cmd, publish
                from test_records import post

                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                flow.release()
                for kind in ("guide", "recipe"):
                    publish(
                        flow,
                        cmd(
                            flow,
                            kind,
                            title="Tea " + kind,
                            locale="en",
                            slug="tea",
                            body="Brew carefully",
                            base=0,
                        ),
                    )
                lesson = post(flow, "14-012", {"question": "Drink?", "answer": "Tea"})
                publish(flow, cmd(flow, "course", origin=lesson, locale="en"))
                publish(
                    flow,
                    cmd(
                        flow,
                        "template",
                        title="Tea news",
                        en="Hello {name}",
                        si="Hello {name}",
                        ta="Hello {name}",
                    ),
                )
                publish(
                    flow,
                    cmd(
                        flow,
                        "rule",
                        metric="stock",
                        operator="ge",
                        threshold="0",
                        task="risk",
                    ),
                )
                from test_members import issue

                issue(flow, "gift_card")
                check("club")
                with Session(flow.engine) as db:
                    entries = list(
                        db.scalars(select(Entry).where(Entry.outlet == shop.outlet))
                    )
                    for kind, state in [
                        ("message", "read"),
                        ("renewal", "collected"),
                        ("gift", "collected"),
                        ("task", "resolved"),
                        ("certificate", "awarded"),
                        ("community_recipe", "submitted"),
                        ("consent", "disabled"),
                    ]:
                        assert [r.state for r in entries if r.kind == kind] == [state]
                return
            if item == -4:
                if not api_build:
                    pytest.skip("Requires API storefront")
                check("workspaces")
                from app.features.records.policy import DIRECTORY

                vectors = json.loads(Path("tests/workspaces.json").read_text())
                expected = (
                    set(vectors)
                    if os.getenv("FULL_WORKSPACES")
                    else {
                        k
                        for k, v in DIRECTORY.items()
                        if any(x["label"] == "Reason" for x in v["fields"])
                    }
                    | {"UX-14-012", "UX-05-001"}
                )
                with Session(flow.engine) as db:
                    rows = db.execute(
                        select(WorkspaceRecord, Revision)
                        .join(Revision, Revision.target == WorkspaceRecord.id)
                        .where(
                            WorkspaceRecord.outlet == shop.outlet, Revision.version == 1
                        )
                    ).all()
                    assert (
                        len(rows) == len(expected)
                        and {r.code for r, _ in rows} == expected
                    )
                    for r, rev in rows:
                        fields = {
                            x["label"]: v
                            for x, v in zip(
                                DIRECTORY[r.code]["fields"],
                                vectors[r.code],
                                strict=True,
                            )
                        }
                        assert rev.command["data"]["reason"] == "Save " + r.code
                        assert rev.snapshot["fields"] == fields
                        assert rev.snapshot["maker"] == str(r.maker) == str(rev.actor)
                        if r.code == "UX-05-030":
                            fields["Reason"] = "Corrected business reason"
                        assert r.fields == fields
                record_testsuite_property("workspace_sql_count", len(rows))
                return
            if item in (-1, -2, -3):
                if not api_build:
                    pytest.skip("Requires API storefront")
                shop.c.post(shop.cat, json=CAT).raise_for_status()
                shop.release()
                flow.setup()
                flow.release()
                check({-1: "deliverydesk", -2: "register", -3: "network"}[item])
                assert flow.free() == 9
                return
            if item is not None:
                product = json.loads(
                    subprocess.check_output(
                        [
                            "node",
                            "--import",
                            "tsx",
                            "--input-type=module",
                            "-e",
                            "import {items,categories} from './src/features/catalog/defaults.ts';const p=items["
                            + str(item)
                            + "];console.log(JSON.stringify({...p,category:categories[p.cat]}))",
                        ],
                        cwd=frontend,
                    )
                )

                def localized(values: list[str]) -> dict[str, str]:
                    return dict(zip(("en", "si", "ta"), values, strict=True))

                assert product["size"] == "100 g"
                if not api_build:
                    shop.c.post(
                        shop.cat, json={**CAT, "name": localized(product["category"])}
                    ).raise_for_status()
                check("import")
                assert (
                    shop.c.get(shop.public + "/black", params=shop.params).status_code
                    == 404
                )
                draft = shop.c.get(shop.product).json()
                assert draft["published"] is None and draft["name"] == localized(
                    product["name"]
                )
                if api_build:
                    check("manage")
                    original = shop.c.cookies["__Host-bimketha"]
                    shop.c.cookies.clear()
                    try:
                        shop.c.cookies.set("__Host-bimketha", flow.tokens[2])
                        destination = Shop(shop.c, flow.dest)
                        shop.c.post(destination.cat, json=CAT).raise_for_status()
                        destination.release()
                    finally:
                        shop.c.cookies.clear()
                        shop.c.cookies.set("__Host-bimketha", original)
                    check("supply")
                    assert flow.free(True) == 0
                    assert flow.free() == 0
                    with Session(flow.engine) as db:
                        lot = db.scalars(
                            select(Batch).filter_by(
                                outlet=flow.src, code="S" + flow.code
                            )
                        ).one()
                        assert lot.recalled and lot.used_g == 1030
                        assert set(
                            db.scalars(
                                select(SupplyEntry.action).filter_by(outlet=flow.src)
                            )
                        ) == {"award", "offer", "labour", "return_bulk", "label"}
                        assert db.scalar(
                            select(Audit.id).filter_by(
                                outlet=flow.src,
                                action="supply.recall_source",
                                target=lot.source,
                            )
                        )
                    assert shop.c.get(shop.product).json()["published"]
                else:
                    shop.c.post(
                        shop.product + "/publish",
                        json={"version": 1, "reason": "Sandbox release"},
                    ).raise_for_status()
                flow.setup()
                flow.release()
                check("project")
                drain(flow.engine, outlet=shop.outlet)
                with Session(flow.engine) as db:
                    order, q = db.execute(
                        select(Order, Quote)
                        .join(Quote)
                        .where(Quote.outlet == shop.outlet)
                    ).one()
                    assert order.state == "paid" and q.total == product["price"]
                    emails = db.execute(
                        select(
                            OrderEvent.state, MailJob.template_id, MailAttempt.message
                        )
                        .select_from(OrderEvent)
                        .join(MailJob)
                        .join(MailAttempt)
                        .where(OrderEvent.order_id == order.id)
                    ).all()
                    assert sorted(r.state for r in emails) == ["paid", "pending"]
                    assert all(
                        r.template_id and "Subject: Sandbox order" in r.message
                        for r in emails
                    )
                    print(
                        product["name"][0],
                        product["size"],
                        q.total,
                        order.state,
                        "two template captures",
                    )
                assert flow.free() == 8
                if api_build:
                    second = uuid4().hex
                    with Session(flow.engine) as db, db.begin():
                        buyer = db.get_one(BrowserSession, digest(flow.tokens[3]))
                        db.add(
                            BrowserSession(
                                digest=digest(second),
                                account=buyer.account,
                                expires=buyer.expires,
                                device="Second shopper device",
                            )
                        )
                    flow.tokens.append(second)
                    check("members")
                    check("checkout")
                    check("finance")
                    assert flow.free() == 8
                return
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
            if api_build:
                with Session(flow.engine) as db:
                    row = db.scalars(
                        select(WorkspaceRecord).filter_by(
                            outlet=shop.outlet, code="UX-09-002"
                        )
                    ).one()
                    assert row.fields["Supplier"] == "Fictional market"
                    assert row.state == "applied"
                    assert sorted(
                        db.scalars(select(Revision.version).filter_by(target=row.id))
                    ) == [1, 2, 3, 4]
                    guide = db.scalars(
                        select(Entry).filter_by(outlet=shop.outlet, kind="guide")
                    ).one()
                    assert guide.state == "published"
                    assert guide.details["title"] == "Tea guide"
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
