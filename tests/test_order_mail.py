from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from email import policy
from email.parser import Parser

import pytest
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_notifications import setup_notice
from test_orders import key, send
from test_payments import get

from app.features.identity.models import Account
from app.features.orders import mail
from app.features.orders.models import MailAttempt, MailJob
from app.workers.notifications import drain


def path(f: Flow) -> str:
    return f"outlets/{f.src}/order-notices/email"


def consent(
    f: Flow, version: int = 0, enabled: bool = True, locale: str = "en"
) -> None:
    assert (
        send(f, path(f), version=version, key=key(), enabled=enabled, locale=locale)[
            "version"
        ]
        == version + 1
    )


def test_preferences(flow: Flow) -> None:
    f = flow
    p = path(f)
    assert get(f, p) == {"enabled": False, "locale": "en", "version": 0}
    setup_notice(f)
    token = key()

    def change(_: int) -> object:
        return send(f, p, key=token, version=0, enabled=True, locale="si")

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(change, range(2))
    assert a == b == get(f, p)
    assert not get(f, p, 1)["enabled"]
    assert not get(f, p.replace(f.src, f.dest))["enabled"]
    send(f, p, status=409, key=token, version=0, enabled=False, locale="si")
    send(f, p, status=409, key=key(), version=0, enabled=False, locale="si")
    send(
        f,
        p,
        status=422,
        key=key(),
        version=1,
        enabled=True,
        locale="en",
        recipient=key(),
    )
    drain(f.engine, outlet=f.src)
    assert get(f, p + "/history") == []


@pytest.mark.parametrize(
    ("locale", "title"),
    [("en", "Order update"), ("si", "ඇණවුමේ තත්ත්වය"), ("ta", "ஆர்டர் நிலை")],
)
def test_capture(flow: Flow, locale: str, title: str) -> None:
    f = flow
    consent(f, locale=locale)
    base, event, _ = setup_notice(f)
    history = path(f) + "/history"
    with Session(f.engine) as db:
        assert mail.dispatch(db, f.src)
        db.rollback()
    assert get(f, history)[0]["status"] == "queued"
    with ThreadPoolExecutor(2) as pool:
        list(pool.map(lambda _: drain(f.engine, 2, f.src), range(2)))
    (row,) = get(f, history)
    assert row["status"] == "captured" and row["next_attempt"] is None
    (attempt,) = row["attempts"]
    msg = Parser(policy=policy.default).parsestr(attempt["message"])
    assert msg["Subject"] == title and msg["To"] == "sandbox@example.invalid"
    assert row["order_id"] in msg.get_content()
    assert not get(f, history, 1) and not get(f, history.replace(f.src, f.dest))
    assert get(f, base)[0]["id"] == str(event)
    with Session(f.engine) as db:
        db.get_one(MailAttempt, (event, 1)).message = "edited"
        with pytest.raises(DBAPIError):
            db.flush()


def test_withdrawal(flow: Flow) -> None:
    f = flow
    consent(f)
    base, _, _ = setup_notice(f)
    consent(f, 1, False)
    consent(f, 2)
    drain(f.engine, outlet=f.src)
    (row,) = get(f, path(f) + "/history")
    assert row["status"] == "cancelled" and row["attempts"][0]["message"] is None
    assert len(get(f, base)) == 1


@pytest.mark.parametrize("recover", [True, False])
def test_mail_backoff(flow: Flow, recover: bool) -> None:
    f = flow
    consent(f)
    _, event, owner = setup_notice(f)
    with Session(f.engine) as db, db.begin():
        db.get_one(Account, owner).active = False
    for n in (1, 2, 3):
        with Session(f.engine) as db, db.begin():
            if recover and n == 3:
                db.get_one(Account, owner).active = True
            before = datetime.now(UTC)
            assert mail.dispatch(db, f.src)
            assert not mail.dispatch(db, f.src)
            job = db.get_one(MailJob, event)
            if n < 3:
                assert job.due >= before + timedelta(seconds=30 * n)
                job.due = before
    with Session(f.engine) as db, db.begin():
        db.get_one(Account, owner).active = True
    result = get(f, path(f) + "/history")[0]
    assert result["status"] == ("captured" if recover else "failed")
    assert len(result["attempts"]) == 3
    assert result["attempts"][0]["outcome"] == "recipient_unavailable"
