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
