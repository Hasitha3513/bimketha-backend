from datetime import timedelta
from typing import Any

from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_controls import launch, quote
from test_delivery import pay
from test_engagement import cmd as course
from test_engagement import publish
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_members import issue
from test_orders import key, send
from test_partners import activate, cmd, handover, sale
from test_partners import post as settle
from test_payments import get
from test_records import approve, base, draft, post, step, write
from test_stage_a import PERIOD, journal

from app.features.governance.models import Grant
from app.features.identity.models import BrowserSession
from app.features.identity.service import digest
from app.features.inventory.commands import today
from app.features.records.periods import CHECKS, REPORTS

Row = dict[str, Any]


def url(f: Flow, c: str) -> str:
    return base(f) + "workspaces/UX-" + c


def seed(f: Flow) -> None:
    with Session(f.engine) as db, db.begin():
        actor = db.get_one(BrowserSession, digest(f.tokens[0]))
        db.add(
            Grant(
                outlet=f.dest,
                role="manager",
                account=actor.account,
                expires=actor.expires,
            )
        )
    f.release()
    a = activate(f, "agent", rate=5)
    handover(f, sale(f, a))
    launch(f)
    order = send(f, "orders", status=201, key=key(), quote_id=quote(f)["id"])["id"]
    pay(f, order)
    handover(f, order)
    activate(
        f, "trade", price=400, minimum=5, days=7, credit=3500, slug="black", sku="TEA1"
    )
    commitment = cmd(f, "commit", 2, units=8, version=1)
    settle(f, commitment)
    settle(f, cmd(f, "invoice", commitment=commitment["id"]))
    issue(f, "gift_card")
    approve(f, journal(f, PERIOD))
    lesson = post(f, "14-012", {"question": "Drink?", "answer": "Tea"})
    published = publish(f, course(f, "course", origin=lesson, locale="en"))
    course(f, "attempt", published, 2, member=True, answer="tea")
    daily(f)


def daily(f: Flow, reference: str = "register") -> None:
    for c in ("14-009", "13-011"):
        data = draft(f, c)
        data["evidence"] = f"Daily {today()} {reference}"
        saved = write(f, base(f) + "records", **data)
        submitted = step(f, saved, "submit")
        step(
            f,
            submitted,
            "review",
            1,
            decision="approve",
            verification={
                "summary": submitted["assessment"]["summary"],
                "evidence": data["evidence"],
            },
        )


def load(f: Flow, c: str) -> Row:
    lines = get(f, url(f, c) + f"/period?start={today()}&end={today()}")
    assert lines, c
    line = lines[0]
    values = {
        "06-029": {"Tier requirement": "1"},
        "05-018": {"Release date": str(today())},
        "13-023": {"Revenue": "1000"},
    }
    options = {"Statement total": str(line["closing"])} if c in CHECKS else {}
    return draft(f, c, options, line["source"], **values.get(c, {}))


def cases(f: Flow) -> list[Row]:
    seed(f)
    return [load(f, c) for c in sorted(REPORTS | CHECKS)]


def test_periods(flow: Flow) -> None:
    f = flow
    assert len(REPORTS) == 26 and len(CHECKS) == 15
    for data in cases(f):
        c = data["code"][3:]
        yesterday = today() - timedelta(days=1)
        query = url(f, c) + f"/period?start={yesterday}&end={yesterday}"
        earlier = get(f, query)
        get(f, query, 2, 403)
        assert all(
            row["source"]["id"].startswith(f"{yesterday}/{yesterday}/")
            for row in earlier
        )
        assert all(row["closing"] in (None, "0.00", "0") for row in earlier)
        if c in CHECKS:
            assert data["options"]["Statement total"] != "None"
        expected = {
            "05-017": ("Commission earned", "80"),
            "06-045": ("Stock", "6"),
            "09-016": ("Amount", "1373.33"),
            "10-001": ("Outstanding credit", "3200"),
            "12-027": ("Commission", "80"),
            "13-020": ("Outstanding points", "46"),
            "13-021": ("Issued value", "100"),
            "14-001": ("Campaign revenue", "3000"),
            "14-016": ("Certificates", "1"),
        }
        if c in expected:
            field, value = expected[c]
            assert data["source"]["fields"][field] == value
        preview = send(
            f,
            url(f, c) + "/preview",
            fields=data["fields"],
            source=data["source"],
            statement=data["options"].get("Statement total"),
        )
        assert preview["allowed"], (c, preview)
        saved = write(f, base(f) + "records", **data)
        sent = step(f, saved, "submit")
        proof = {"summary": sent["assessment"]["summary"], "evidence": sent["evidence"]}
        signed = step(f, sent, "review", 1, decision="approve", verification=proof)
        assert signed["source"] == data["source"] and not signed["result"]
        assert signed["state"] == "approved"


def test_scope_and_recheck(flow: Flow) -> None:
    f = flow
    path = url(f, "13-016") + "/period"
    date = today()
    query = path + f"?start={date}&end={date}"
    for actor in (1, 2, 3):
        get(f, query, actor, 403)
    get(f, path + f"?start={date}&end={date + timedelta(days=1)}", status=422)
    get(f, path + f"?start={date - timedelta(days=366)}&end={date}", status=422)
    data = load(f, "13-016")
    target = base(f) + "records"
    rejected: Row
    for options in ({}, {"Statement total": "10"}, {"Statement total": "NaN"}):
        rejected = data | {"options": options}
        write(
            f,
            target,
            status=422 if options.get("Statement total") != "10" else 409,
            **rejected,
        )
    write(
        f, target, status=409, **(data | {"fields": data["fields"] | {"Inflows": "7"}})
    )
    write(
        f,
        target,
        status=409,
        **(data | {"source": data["source"] | {"version": "stale"}}),
    )
    saved = write(f, target, **data)
    sub = step(f, saved, "submit")
    approve(f, journal(f, PERIOD))
    step(
        f,
        sub,
        "review",
        1,
        409,
        decision="approve",
        verification={"summary": sub["assessment"]["summary"], "evidence": "test"},
    )
    assert load(f, "13-016")["fields"]["Outflows"] == "10"
    yesterday = date - timedelta(days=1)
    assert (
        get(f, path + f"?start={yesterday}&end={yesterday}")[0]["source"]["fields"][
            "Outflows"
        ]
        == "0"
    )
    get(f, query.replace(f.src, f.dest), status=403)


def test_daily_statements(flow: Flow) -> None:
    f = flow
    query = f"/period?start={today()}&end={today()}"
    assert get(f, url(f, "14-009") + query) == []
    get(f, url(f, "14-012") + query, status=422)
    daily(f)
    for c in ("14-009", "13-011"):
        assert len(get(f, url(f, c) + query)) == 1
    daily(f, "duplicate")
    for c in ("14-009", "13-011"):
        get(f, url(f, c) + query, status=409)
