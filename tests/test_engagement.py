from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_delivery import pay
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_payments import get
from test_pos import bill, setup
from test_records import post

from app.features.governance.models import Grant
from app.features.inventory.commands import today

Row = dict[str, Any]
ITEMS = [{"slug": "black", "sku": "TEA1", "units": 2}]


def root(f: Flow) -> str:
    return f"outlets/{f.src}/engagement/"


def cmd(
    f: Flow,
    a: str,
    r: Row | None = None,
    who: int = 0,
    status: int = 200,
    member: bool = False,
    **values: Any,
) -> Any:
    target = {"target": r["id"], "version": r["version"]} if r else {}
    return send(
        f,
        root(f) + ("mine" if member else "staff"),
        who,
        status,
        **{"key": key(), "action": a, "reason": "Demo", **target, **values},
    )


def publish(f: Flow, r: Row) -> Any:
    if r["state"] == "draft":
        r = cmd(f, "submit", r)
    cmd(f, "publish", r, status=409)
    r = cmd(f, "approve", r, 1)
    return cmd(f, "publish", r)


def test_refills(flow: Flow) -> None:
    f = flow
    path = root(f) + "mine"
    plan = cmd(
        f, "plan", member=True, items=ITEMS, title="Tea", days=14, due=str(today())
    )
    cmd(f, "prepare", plan, 2, 404, True)

    def prepare_due(_: int) -> Any:
        return cmd(f, "prepare", plan, member=True)

    with ThreadPoolExecutor(2) as pool:
        a, b = pool.map(prepare_due, range(2))
    assert a == b and len(get(f, path)) == 2 and not get(f, path, 2)
    assert not get(f, "orders") and not get(f, "cart?outlet=" + f.src)["items"]
    paused = cmd(f, "pause", plan, member=True)
    cmd(f, "collect", a, status=409, member=True)
    cmd(f, "resume", paused, member=True)
    token = key()
    c = cmd(f, "collect", a, member=True, key=token)
    assert c == cmd(f, "collect", a, member=True, key=token)
    cmd(f, "collect", a, member=True, status=409)
    assert get(f, "cart?outlet=" + f.src)["items"] == ITEMS
    current = next(r for r in get(f, path) if r["kind"] == "plan")
    assert current["details"]["due"] == str(today() + timedelta(days=14))
    cmd(f, "prepare", current, member=True, status=409)
    cmd(f, "cancel", current, member=True)
    assert not get(f, "orders")


def test_gift(flow: Flow) -> None:
    f = flow
    gift = cmd(
        f,
        "gift",
        member=True,
        title="Box",
        items=ITEMS,
        recipient="Example",
        message="Enjoy",
    )
    cmd(f, "collect", gift, 1, 404, True)
    cmd(f, "collect", gift, member=True)
    assert get(f, "cart?outlet=" + f.src)["items"] == ITEMS
    cmd(
        f,
        "gift",
        member=True,
        status=422,
        title="Box",
        items=ITEMS * 2,
        recipient="Example",
        message="Enjoy",
    )
    assert not get(f, root(f) + "staff")


def test_website(flow: Flow) -> None:
    f = flow
    path = root(f) + "published"
    fields: Row = {
        "title": "Island test",
        "slug": "home",
        "locale": "en",
        "base": 0,
        "body": "Tea",
        "media": "/media/1.jpeg",
    }
    cmd(f, "page", who=2, status=403, **fields)
    invalid: Row = {**fields, "media": "javascript:bad"}
    cmd(f, "page", status=422, **invalid)
    a = cmd(f, "page", **fields)
    b = cmd(f, "page", **fields)
    assert not get(f, path)
    a = cmd(f, "submit", a)
    cmd(f, "approve", a, status=403)
    a = cmd(f, "approve", a, 1)
    assert not get(f, path)
    live = cmd(f, "publish", a)
    assert get(f, path)[0]["details"]["media"] == fields["media"]
    stale = cmd(f, "approve", cmd(f, "submit", b), 1)
    cmd(f, "publish", stale, status=409)
    fields.update(base=1, title="Private")
    cancelled = cmd(f, "page", **fields)
    cmd(f, "discard", cancelled)
    cmd(f, "submit", cancelled, status=409)
    assert get(f, path)[0]["details"]["title"] == "Island test"
    replacement = publish(f, cmd(f, "page", **fields))
    cmd(f, "unpublish", live, status=409)
    assert len(get(f, path)) == 1
    cmd(f, "unpublish", replacement)
    assert not get(f, path)


def test_assistant(flow: Flow) -> None:
    f = flow
    for kind in ("recipe", "guide"):
        publish(
            f,
            cmd(
                f, kind, locale="si", slug="tea", title="තේ", body="Ceylon tea", base=0
            ),
        )
    path = root(f) + "assistant?q=tea"
    assert not get(f, path)
    assert len(get(f, path + "&locale=si")) == 2
    assert not get(f, path.replace(f.src, f.dest) + "&locale=si")


def test_moderation(flow: Flow) -> None:
    f = flow
    r = cmd(
        f,
        "review",
        member=True,
        who=2,
        title="Sample",
        body="Demo",
        rating=4,
        slug="black",
        locale="en",
    )
    r = cmd(f, "reject", r, 1)
    assert not get(f, root(f) + "published")
    r = cmd(f, "revise", r, 2, member=True, title="Tea", body="Revised")
    r = publish(f, r)
    flag = cmd(f, "flag", r, 3, member=True)
    assert "owner" not in get(f, root(f) + "published")[0]
    cmd(f, "dismiss", flag, 1)
    cmd(f, "unpublish", r)
    assert not get(f, root(f) + "published")


def test_course(flow: Flow) -> None:
    f = flow
    lesson = post(f, "14-012", {"question": "Drink?", "answer": "Tea"})
    r = publish(f, cmd(f, "course", origin=lesson, locale="en"))
    assert "answer" not in get(f, root(f) + "published")[0]["details"]
    cmd(f, "attempt", r, 2, 422, True, answer="Coffee")
    cmd(f, "attempt", r, 2, member=True, answer="tea")
    cmd(f, "attempt", r, 2, 409, True, answer="TEA")
    assert get(f, root(f) + "report")["certificates"] == 1
    cmd(f, "unpublish", r)
    cmd(f, "attempt", r, 3, 404, True, answer="Tea")


def test_messages(flow: Flow) -> None:
    f = flow
    user = get(f, "auth/me", 2)
    lines: Row = {"en": "Hello {name}", "si": "ආයුබෝවන් {name}", "ta": "வணக்கம் {name}"}
    invalid: Row = {**lines, "en": "{email}"}
    cmd(f, "template", status=422, title="Hi", **invalid)
    t = publish(f, cmd(f, "template", title="Hi", **lines))
    cmd(f, "notify", t, status=403, recipient=user["id"])
    cmd(f, "consent", who=2, member=True, locale="ta", enabled=True, version=0)
    cmd(f, "notify", t, recipient=user["id"])
    cmd(f, "notify", t, status=409, recipient=user["id"])
    cmd(f, "consent", who=3, member=True, locale="si", enabled=True, version=0)
    other = get(f, "auth/me", 3)
    cmd(f, "notify", t, recipient=other["id"])
    assert (
        get(f, root(f) + "mine", 3)[0]["details"]["body"] == "ආයුබෝවන් " + other["name"]
    )
    assert not get(f, root(f) + "mine")
    message = get(f, root(f) + "mine", 2)[0]
    assert message["details"]["body"] == "வணக்கம் " + user["name"]
    cmd(f, "read", message, 2, member=True)
    cmd(f, "consent", who=2, member=True, locale="si", enabled=False, version=1)
    cmd(f, "notify", t, status=403, recipient=user["id"])


def test_analytics(flow: Flow) -> None:
    f = flow
    shift = setup(f)
    send(f, f"outlets/{f.src}/pos/receipts", **bill(shift))
    order = send(f, "orders", status=201, quote_id=prepare(f, units=1), key=key())
    payment = pay(f, order["id"])
    path = root(f) + "report"
    get(f, path, 2, 403)
    report = get(f, path, 1)
    assert [float(report[k]) for k in ("online", "till", "net")] == [1600, 3200, 4800]
    assert float(get(f, path.replace(f.src, f.dest), 2)["net"]) == 0
    rule = publish(
        f, cmd(f, "rule", metric="stock", threshold="10", operator="le", task="risk")
    )
    task = cmd(f, "evaluate", rule)
    assert task["kind"] == "task" and cmd(f, "evaluate", rule) == task
    assert get(f, path)["open_tasks"] == 1
    cmd(f, "resolve", task)
    assert get(f, path)["open_tasks"] == 0

    refund = send(f, f"payments/{payment}/refunds", key=key(), reason="Demo")
    assert float(get(f, path)["metrics"]["returns"]) == 1600
    for action in ("approve_refund", "post_refund", "post_refund"):
        send(
            f,
            f"outlets/{f.src}/payments/{payment}/review",
            1,
            action=action,
            reason="checked",
            refund_id=refund["id"],
        )
    assert float(get(f, path)["net"]) == 3200
    period = get(f, root(f) + f"period?start={today()}&end={today()}&area=outlet")
    assert float(next(r for r in period if r["metric"] == "net")["value"]) == 3200


def test_release_requires_current_grants(flow: Flow) -> None:
    f = flow
    data: Row = {
        "title": "Restricted",
        "slug": "demo",
        "locale": "en",
        "body": "Draft",
        "base": 0,
        "key": key(),
    }
    draft = cmd(f, "guide", **data)
    assert cmd(f, "guide", **data) == draft
    data["title"] = "Other"
    cmd(f, "guide", status=409, **data)
    approved = cmd(f, "approve", cmd(f, "submit", draft), 1)
    with Session(f.engine) as db, db.begin():
        db.execute(
            update(Grant)
            .where(Grant.outlet == f.src, Grant.role == "reviewer")
            .values(revoked=True)
        )
    cmd(f, "publish", approved, status=403)
    get(f, root(f) + "staff", 1, 403)
    assert not get(f, root(f) + "published")


def test_refill_cart_rollback(flow: Flow) -> None:
    f = flow
    plan = cmd(
        f, "plan", member=True, items=ITEMS, title="Tea", days=7, due=str(today())
    )
    renewal = cmd(f, "prepare", plan, member=True)
    send(f, "cart/line", outlet=f.src, version=0, slug="black", sku="TEA1", units=998)
    cmd(f, "collect", renewal, member=True, status=409)
    assert get(f, "cart?outlet=" + f.src)["items"][0]["units"] == 998
    assert cmd(f, "prepare", plan, member=True) == renewal
    cmd(f, "cancel", plan, member=True)
    assert all(r["state"] == "cancelled" for r in get(f, root(f) + "mine"))


def test_campaign_permissions_and_replay(flow: Flow) -> None:
    from test_order_mail import consent, path

    from app.features.inventory.commands import now

    f = flow
    consent(f)
    template = publish(
        f,
        cmd(
            f,
            "template",
            title="Offers",
            en="Hi {name}",
            si="Hello {name}",
            ta="Welcome {name}",
        ),
    )
    due = now().isoformat()
    cmd(f, "schedule", template, status=422, due=due)
    for who in [0, 2, 3]:
        cmd(
            f,
            "consent",
            who=who,
            member=True,
            enabled=True,
            locale="en" if who != 3 else "ta",
            version=0,
        )
    cmd(f, "schedule", template, 1, 403, due=due)
    job = cmd(f, "schedule", template, due=due, audience="en")
    assert job["details"]["eligible"] == 2
    cmd(f, "consent", member=True, enabled=False, locale="en", version=1)
    assert get(f, path(f))["enabled"]
    changes = next(r for r in get(f, root(f) + "mine") if r["kind"] == "consent")
    assert [x["state"] for x in changes["details"]["timeline"]] == [
        "disabled",
        "enabled",
    ]
    assert len(get(f, root(f) + "mine", 2)[0]["details"]["timeline"]) == 1
    cmd(f, "run_due", job, 1, 403)
    token = key()
    result = cmd(f, "run_due", job, key=token)
    assert cmd(f, "run_due", job, key=token) == result
    assert result["details"]["history"][0]["sent"] == 1
    cmd(f, "run_due", job, status=409)
    for who in [0, 2, 3]:
        messages = [r for r in get(f, root(f) + "mine", who) if r["kind"] == "message"]
        assert len(messages) == int(who == 2)
    more = cmd(f, "schedule", template, due=now().isoformat(), audience="en")
    assert cmd(f, "run_due", more)["details"]["history"][0]["sent"] == 0


def test_worker_recovery(flow: Flow) -> None:
    from uuid import UUID

    from app.features.engagement.jobs import dispatch
    from app.features.engagement.models import Entry
    from app.features.inventory.commands import now

    f = flow
    rule = publish(
        f, cmd(f, "rule", metric="stock", threshold="0", operator="ge", task="risk")
    )
    future = cmd(f, "schedule", rule, due=(now() + timedelta(days=1)).isoformat())
    cmd(f, "run_due", future, status=409)
    assert cmd(f, "stop_job", future)["state"] == "cancelled"
    jobs = [cmd(f, "schedule", rule, due=now().isoformat()) for _ in range(2)]

    def run(_: int) -> bool:
        with Session(f.engine) as db, db.begin():
            return dispatch(db, f.src)

    with ThreadPoolExecutor(3) as pool:
        assert sum(pool.map(run, range(3))) == 2
    assert get(f, root(f) + "report")["open_tasks"] == 1
    cmd(f, "run_due", jobs[0], status=409)
    overdue = cmd(f, "schedule", rule, due=now().isoformat())
    cmd(f, "unpublish", rule)
    for state in ("retry", "retry", "blocked"):
        with Session(f.engine) as db, db.begin():
            db.get_one(Entry, UUID(overdue["id"])).due_at = now()
        assert run(0)
        current = next(r for r in get(f, root(f) + "staff") if r["id"] == overdue["id"])
        assert current["state"] == state
    assert not run(0)
    assert len(current["details"]["history"]) == 3
    cmd(f, "retry_job", current, 1, 403)
    cmd(f, "stop_job", cmd(f, "retry_job", current))


def test_period_scope(flow: Flow) -> None:
    from test_orders import API

    f = flow
    shift = setup(f)
    send(f, f"outlets/{f.src}/pos/receipts", **bill(shift))
    order = send(f, "orders", status=201, quote_id=prepare(f, units=1), key=key())
    pay(f, order["id"])
    path = root(f) + "period"
    params = f"?start={today()}&end={today()}"
    get(f, path + params, 2, 403)
    get(f, path + "?start=2026-01-02&end=2026-01-01", 0, 422)
    rows = get(f, path + params, 1)
    assert any(r["area"] == "stock" for r in rows)
    assert sum(float(r["value"]) for r in rows if r["area"] == "sales") == 2
    assert sum(float(r["value"]) for r in rows if r["area"] == "finance") == 4800
    for query, total in [(params, 4800), ("?start=2000-01-01&end=2000-01-01", 0)]:
        data = get(f, path + query + "&area=outlet")
        assert all(r["area"] == "outlet" for r in data)
        assert float(next(r["value"] for r in data if r["metric"] == "net")) == total
    assert (
        f.c.get(API + path + ".csv" + params, headers=f.headers(1)).status_code == 403
    )
    csv = f.c.get(API + path + ".csv" + params, headers=f.headers(0))
    assert csv.status_code == 200 and "outlet,net,LKR,4800" in csv.text


def test_course_origin_reversal(flow: Flow) -> None:
    from test_workspace_controls import apply_record, reverse

    row = apply_record(flow, "14-014", {"title": "Tea quiz", "content": "Tea lesson"})
    course = publish(flow, cmd(flow, "course", origin=row["result"], locale="en"))
    assert get(flow, root(flow) + "published")[0]["details"]["title"]
    reverse(flow, row)
    assert not get(flow, root(flow) + "published")
    cmd(flow, "attempt", course, 2, 422, True, answer="Tea")


def test_staff_and_partner_ledgers(flow: Flow) -> None:
    from test_partners import activate, handover, sale
    from test_records import find, op

    f = flow
    f.release()
    handover(f, sale(f, activate(f, "agent", rate=5)))
    employee = post(
        f, "06-009", {"rate": "100"}, None, Outlet=f.src, **{"Assigned outlet": f.src}
    )
    op(f, "hire", find(f, employee))
    op(f, "present", op(f, "shift", employee=employee, day=str(today())))
    path = root(f) + f"period?start={today()}&end={today()}&area="
    staff = get(f, path + "staff")
    assert any(r["metric"] == "shift present" and int(r["value"]) == 1 for r in staff)
    assert any(
        r["metric"] == "commission" and float(r["value"]) == 80
        for r in get(f, path + "partner")
    )
    assert not get(f, path.replace(f.src, f.dest) + "partner", 2)


def test_public_directory_requires_both_outlets(flow: Flow) -> None:
    f = flow
    path = root(f) + "published"

    def configure(who: int, version: int, enabled: bool) -> str:
        site = who == 2
        result = send(
            f,
            f"outlets/{f.dest if site else f.src}/delivery/options",
            who,
            kind="site" if site else "link",
            code=f.src if site else f.dest,
            name="Hill counter",
            key=key(),
            version=version,
            enabled=enabled,
            reason="Directory test",
        )
        return str(result["id"])

    site_id = configure(2, 0, True)
    publish(
        f,
        cmd(
            f,
            "page",
            slug="outlet-" + site_id,
            locale="en",
            title="Kandy",
            body="Open weekdays",
            base=0,
        ),
    )
    assert not get(f, path)
    configure(0, 0, True)
    assert [row["details"]["title"] for row in get(f, path)] == ["Kandy"]
    assert not get(f, path + "?locale=ta")
    assert not get(f, f"outlets/{f.dest}/engagement/published")
    configure(2, 1, False)
    assert not get(f, path)
    configure(2, 2, True)
    assert len(get(f, path)) == 1
    configure(0, 1, False)
    assert not get(f, path)


def test_storefront_settings(flow: Flow) -> None:
    for slug, valid, invalid in [
        ("seasonal-theme", "festive", "external.css"),
        ("agent-example", "5", "101"),
    ]:

        def make(body: str, status: int = 200, slug: str = slug) -> Any:
            return cmd(
                flow,
                "page",
                slug=slug,
                locale="en",
                base=0,
                title="Display",
                body=body,
                status=status,
            )

        make(invalid, 422)
        row = make(valid)
        cmd(flow, "revise", row, title="Invalid", body=invalid, status=422)
        sent = cmd(flow, "submit", row)
        cmd(flow, "approve", sent, status=403)
        assert publish(flow, sent)["details"]["body"] == valid

    for prefix, locale in [("", "en"), ("/si", "si"), ("/ta", "ta")]:
        response = flow.c.get(
            prefix + "/guide/tea/?outlet=test&next=bad", follow_redirects=False
        )
        assert response.status_code == 307
        assert (
            response.headers["location"] == f"/?outlet=test&guide=tea&locale={locale}"
        )
