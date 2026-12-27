from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.features.governance.bootstrap import provision
from app.features.governance.models import Grant
from app.features.identity import delivery
from app.features.identity.dependencies import COOKIE
from app.features.identity.models import BrowserSession, Challenge
from app.features.identity.service import digest
from app.main import create_app

AUTH = "/api/v1/auth"
HEADERS = {"Origin": "https://localhost:5173", "X-Bimketha-CSRF": "1"}
REASON = {"reason": "Fixture review"}


class Browser:
    def __init__(self, c: TestClient, mail: dict[str, str]):
        self.c = c
        self.mail = mail
        self.email = f"{uuid4()}@example.com"
        self.engine = c.app.state.engine  # type: ignore[attr-defined]

    def issue(self, purpose: str) -> dict[str, str]:
        data = {"email": self.email, "purpose": purpose}
        if purpose == "register":
            data["name"] = "Tester"
        r = self.c.post(AUTH + "/challenge", json=data)
        assert r.status_code == 202, r.text
        code = self.mail[self.email]
        assert code not in r.text
        return {"email": self.email, "code": code}

    def connect(self, purpose: str = "register") -> str:
        self.c.cookies.clear()
        r = self.c.post(AUTH + "/verify", json=self.issue(purpose))
        assert r.status_code == 200, r.text
        assert (
            "HttpOnly" in r.headers["set-cookie"]
            and "Secure" in r.headers["set-cookie"]
        )
        return str(r.json()["id"])

    def age(self, minutes: int) -> None:
        with Session(self.engine) as db, db.begin():
            db.execute(
                update(Challenge)
                .where(Challenge.email == self.email)
                .values(issued=datetime.now(UTC) - timedelta(minutes=minutes))
            )


@pytest.fixture
def browser(monkeypatch: pytest.MonkeyPatch) -> Iterator[Browser]:
    mail: dict[str, str] = {}

    def deliver(settings: Settings, email: str, purpose: str, code: str) -> None:
        mail[email] = code

    monkeypatch.setattr(delivery, "send", deliver)
    with TestClient(
        create_app(Settings(browser_origin=HEADERS["Origin"])),
        base_url="https://localhost:5173",
        headers=HEADERS,
    ) as c:
        yield Browser(c, mail)


def test_origin_and_csrf(browser: Browser) -> None:
    c = browser.c
    for headers in [{"Origin": "https://other.example.com"}, {"X-Bimketha-CSRF": ""}]:
        assert (
            c.post(
                AUTH + "/challenge",
                headers=headers,
                json={"email": browser.email, "purpose": "login"},
            ).status_code
            == 403
        )
    assert not browser.mail
    assert c.get(AUTH + "/me").status_code == 401


def test_single_use_and_expiry(browser: Browser) -> None:
    c = browser.c
    data = browser.issue("register")
    assert (
        c.post(
            AUTH + "/challenge", json={"email": browser.email, "purpose": "login"}
        ).status_code
        == 429
    )
    assert c.post(AUTH + "/verify", json={**data, "code": "wrong"}).status_code == 401
    browser.age(11)
    assert c.post(AUTH + "/verify", json=data).status_code == 401
    data = browser.issue("register")
    assert c.post(AUTH + "/verify", json=data).status_code == 200
    assert c.post(AUTH + "/verify", json=data).status_code == 401
    browser.age(2)
    assert c.post(AUTH + "/verify", json=browser.issue("register")).status_code == 409


def test_profile_and_logout(browser: Browser) -> None:
    browser.connect()
    c = browser.c
    assert c.get(AUTH + "/me").json()["memberships"] == []
    data = {"name": "New", "version": 1}
    assert c.patch(AUTH + "/me", json={**data, "role": "manager"}).status_code == 422
    assert c.patch(AUTH + "/me", json=data).json()["version"] == 2
    assert c.patch(AUTH + "/me", json=data).status_code == 409
    token = c.cookies[COOKIE]
    assert c.post(AUTH + "/logout").status_code == 204
    assert (
        c.get(AUTH + "/me", headers={"cookie": f"{COOKIE}={token}"}).status_code == 401
    )


def test_login_recovery_and_expiry(browser: Browser) -> None:
    account = browser.connect()
    c = browser.c
    first = c.cookies[COOKIE]
    browser.age(2)
    assert browser.connect("login") == account
    second = c.cookies[COOKIE]
    browser.age(2)
    assert browser.connect("recover") == account
    for token in [first, second]:
        assert (
            c.get(AUTH + "/me", headers={"cookie": f"{COOKIE}={token}"}).status_code
            == 401
        )
    assert c.get(AUTH + "/me").status_code == 200
    with Session(browser.engine) as db, db.begin():
        db.execute(
            update(BrowserSession)
            .where(BrowserSession.digest == digest(c.cookies[COOKIE]))
            .values(expires=datetime.now(UTC) - timedelta(seconds=1))
        )
    assert c.get(AUTH + "/me").status_code == 401


@pytest.mark.parametrize("case", ["approved", "expired", "revoked", "deadline"])
def test_scoped_review(
    browser: Browser, case: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    c = browser.c
    reviewer = browser.connect()
    reviewer_cookie = {"cookie": f"{COOKIE}={c.cookies[COOKIE]}"}
    browser.email = f"{uuid4()}@example.com"
    manager = browser.connect()
    now = datetime.now(UTC)
    outlet = uuid4().hex
    root = "/api/v1/outlets/" + outlet
    with Session(browser.engine) as db, db.begin():
        provision(db, UUID(manager), outlet, now + timedelta(days=7))
    assert c.get(root + "other/staff").status_code == 403
    assert c.get(root + "/staff", headers=reviewer_cookie).status_code == 403
    assignment = {
        **REASON,
        "account": reviewer,
        "role": "reviewer",
        "expires": (now + timedelta(days=2)).isoformat(),
    }
    grant = c.post(root + "/staff", json=assignment)
    assert grant.status_code == 201, grant.text
    assert c.post(root + "/staff", json=assignment).status_code == 409
    path = root + "/policies/demo"
    data = {**REASON, "version": 0, "content": "draft"}
    revision = c.post(path, json=data).json()["id"]
    assert c.post(path, json=data).status_code == 409
    action = path + "/" + revision
    assert c.post(action + "/approve", json=REASON).status_code == 403
    delegation = {
        **REASON,
        "reviewer": reviewer,
        "deadline": (now + timedelta(hours=1)).isoformat(),
    }
    assert c.post(action + "/delegate", json=delegation).status_code == 200
    assert c.post(action + "/delegate", json=delegation).status_code == 409
    if case == "expired":
        with Session(browser.engine) as db, db.begin():
            db.execute(
                update(Grant)
                .where(Grant.id == UUID(grant.json()["id"]))
                .values(expires=now)
            )
    if case == "deadline":
        monkeypatch.setattr(
            "app.features.governance.service.now", lambda: now + timedelta(hours=2)
        )
    if case == "revoked":
        assert (
            c.post(
                root + "/staff/" + grant.json()["id"] + "/revoke", json=REASON
            ).status_code
            == 204
        )
        assert c.get(path, headers=reviewer_cookie).status_code == 403
        assert c.post(root + "/staff", json=assignment).status_code == 201
    decision = c.post(action + "/approve", headers=reviewer_cookie, json=REASON)
    assert decision.status_code == (200 if case == "approved" else 403)
    events = c.get(root + "/audit").json()
    assert sum(e["action"] == "policy.approved" for e in events) == int(
        case == "approved"
    )
    assert c.get(root + "/audit", headers=reviewer_cookie).status_code == 403
    assert c.post(path, json={**data, "version": 1}).status_code == 201
    assert len(c.get(path).json()) == 2
    assert c.post(
        action + "/approve", headers=reviewer_cookie, json=REASON
    ).status_code in (403, 409)


def test_no_mail_transport_fails_closed() -> None:
    settings = Settings(browser_origin=HEADERS["Origin"], smtp_host=None)
    with TestClient(create_app(settings), headers=HEADERS) as c:
        data = {"email": f"{uuid4()}@example.com", "purpose": "login"}
        for _ in range(2):
            assert c.post(AUTH + "/challenge", json=data).status_code == 503


def test_concurrent_verification(browser: Browser) -> None:
    from concurrent.futures import ThreadPoolExecutor

    data = browser.issue("register")

    def verify_once(_: int) -> int:
        return browser.c.post(AUTH + "/verify", json=data).status_code

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(verify_once, range(2))) == [200, 401]


def test_suspension(browser: Browser) -> None:
    from app.features.identity.models import Account

    account = browser.connect()
    with Session(browser.engine) as db, db.begin():
        db.execute(
            update(Account).where(Account.id == UUID(account)).values(active=False)
        )
    assert browser.c.get(AUTH + "/me").status_code == 401
    browser.age(2)
    assert (
        browser.c.post(AUTH + "/verify", json=browser.issue("login")).status_code == 401
    )


def test_device_inventory_and_revocation(browser: Browser) -> None:
    c = browser.c
    browser.connect()
    token = c.cookies[COOKIE]
    path = AUTH + "/sessions"
    row = c.get(path).json()[0]
    assert row["current"] and "digest" not in row
    assert c.delete(path + "/" + row["id"]).status_code == 409
    browser.age(2)
    browser.connect("login")
    assert len(c.get(path).json()) == 2
    assert c.delete(path + "/" + row["id"]).status_code == 204
    assert (
        c.get(AUTH + "/me", headers={"cookie": f"{COOKIE}={token}"}).status_code == 401
    )
    other = c.get(path).json()[0]
    browser.email = f"{uuid4()}@example.com"
    browser.connect()
    assert c.delete(path + "/" + other["id"]).status_code == 404


def test_mobile_proof_limits_and_replay(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    from app.features.identity.models import LinkChallenge

    c = browser.c
    uid = UUID(browser.connect())
    path = AUTH + "/links"
    phone = "+1" + str(uuid4().int)[:10]
    data = {"destination": phone}
    messages: list[str] = []
    monkeypatch.setattr(
        delivery, "sms", lambda settings, number, code: messages.append(code)
    )

    def age(minutes: int) -> None:
        with Session(browser.engine) as db, db.begin():
            db.execute(
                update(LinkChallenge)
                .where(LinkChallenge.account == uid)
                .values(issued=datetime.now(UTC) - timedelta(minutes=minutes))
            )

    def confirm(value: str) -> int:
        return c.post(path + "/verify", json={"code": value}).status_code

    assert c.post(path + "/challenge", json={"destination": "bad"}).status_code == 422
    assert c.post(path + "/challenge", json=data).status_code == 202
    assert c.post(path + "/challenge", json=data).status_code == 429
    wrong = str((int(messages[0]) + 1) % 10**10).zfill(10)
    for _ in range(5):
        assert confirm(wrong) == 401
    assert confirm(messages[0]) == 401
    age(2)
    assert c.post(path + "/challenge", json=data).status_code == 202
    age(6)
    assert confirm(messages[-1]) == 401
    assert c.post(path + "/challenge", json=data).status_code == 202
    assert confirm(messages[-1]) == 204
    assert confirm(messages[-1]) == 401
    result = c.get(path)
    assert phone not in result.text and result.json()[0]["kind"] == "mobile"
    assert c.delete(path + "/" + result.json()[0]["id"]).status_code == 204
    assert not c.get(path).json()


def test_contact_ownership_and_duplicate(browser: Browser) -> None:
    c = browser.c
    browser.connect()
    path = AUTH + "/links"
    secondary = f"{uuid4()}@example.com"

    def link() -> int:
        assert (
            c.post(path + "/challenge", json={"destination": secondary}).status_code
            == 202
        )
        return c.post(
            path + "/verify", json={"code": browser.mail[secondary]}
        ).status_code

    assert link() == 204
    row = c.get(path).json()[0]
    browser.email = f"{uuid4()}@example.com"
    browser.connect()
    assert not c.get(path).json()
    assert c.delete(path + "/" + row["id"]).status_code == 404
    assert link() == 409


def test_missing_sms_transport_rolls_back(
    browser: Browser, monkeypatch: pytest.MonkeyPatch
) -> None:
    browser.connect()
    config = browser.c.app.state.config  # type: ignore[attr-defined]
    monkeypatch.setattr(config, "sms_gateway", None)
    for _ in range(2):
        assert (
            browser.c.post(
                AUTH + "/links/challenge", json={"destination": "+15550123456"}
            ).status_code
            == 503
        )


@pytest.mark.parametrize(
    "kind", ["verification", "privacy-access", "privacy-correction", "privacy-erasure"]
)
def test_independent_request_review(browser: Browser, kind: str) -> None:
    c = browser.c
    owner = browser.connect()
    outlet = uuid4().hex
    data = {"outlet": outlet, "reference": str(uuid4()), "kind": kind}
    path = AUTH + "/requests"
    queue = AUTH + "/reviews/" + outlet
    result = c.post(path, json=data)
    assert result.status_code == 201
    assert c.post(path, json={**data, "reference": str(uuid4())}).status_code == 409
    route = queue + "/" + result.json()["id"]
    assert c.get(queue).status_code == 403
    decision = {**REASON, "decision": "approve"}
    with Session(browser.engine) as db, db.begin():
        provision(db, UUID(owner), outlet, datetime.now(UTC) + timedelta(days=2))
    assert c.post(route, json=decision).status_code == 403
    browser.email = f"{uuid4()}@example.com"
    manager = browser.connect()
    assert not c.get(path).json()
    with Session(browser.engine) as db, db.begin():
        provision(db, UUID(manager), outlet, datetime.now(UTC) + timedelta(days=2))
    assert c.get(queue).json()[0]["account"] == owner
    assert c.get(queue + "other").status_code == 403
    assert c.post(route, json=decision).json()["state"] == "approved"
    assert c.post(route, json=decision).status_code == 409
