"""Exercise the linked review boundary, not transaction creation in other desks."""

from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, send
from test_partners import activate, sale
from test_payments import get
from test_pos import act, bill, path, setup
from test_records import base, draft, lookup, op, step, write
from test_stage_a import hire
from test_stage_b import transit

from app.features.delivery.models import Shipment
from app.features.engagement.models import Entry
from app.features.finance.models import FinanceEvent
from app.features.inventory.commands import now, today
from app.features.orders.models import Order, Quote
from app.features.packaging.models import Batch
from app.features.partners.models import Proposal
from app.features.pos.models import Receipt
from app.features.records import policy, routing
from app.features.records.models import Revision, WorkspaceRecord

Row = dict[str, Any]


def fixtures(f: Flow) -> None:
    shift = setup(f)
    agent = activate(f, "agent", rate=5)
    activate(f, "franchise", rate=5)
    activate(
        f, "trade", credit=1000, price=400, minimum=1, days=7, slug="black", sku="TEA1"
    )
    order = sale(f, agent)
    send(
        f,
        path(f) + "/receipts",
        **bill(shift, cash="3000", electronic="400", method="card"),
    )
    reversal = send(f, path(f) + "/receipts", **bill(shift))["sale"]
    target = act(f, "reverse", shift=shift, receipt=reversal["id"], restock=True)["id"]
    act(f, "approve", 1, review=target)
    act(f, "post", 1, review=target)
    person = hire(f)
    attendance = op(f, "shift", employee=person["id"], day=str(today()))
    op(f, "present", attendance)
    op(
        f,
        "payroll",
        employee=person["id"],
        month=str(today())[:7],
        extra="0",
        deductions="0",
    )
    op(f, "document", employee=person["id"], category="contract", evidence=key())
    actor = UUID(get(f, "auth/me")["id"])
    owner = UUID(get(f, "auth/me", 2)["id"])
    with Session(f.engine) as db:
        batch = db.scalars(select(Batch.id).filter_by(outlet=f.src)).one()
    transfer = transit(f, str(batch))
    f.post("inventory", "receive_transfer", who=2, allocation=transfer)
    f.post("inventory", "damage", batch=str(batch), units=1)
    with Session(f.engine) as db, db.begin():
        # Synthetic lifecycle snapshots for branches that cannot coexist on a single order.
        original = db.get_one(Order, UUID(order))
        q = db.get_one(Quote, original.quote_id)
        for stage in ("delivered", "failed", "held", "dispatched"):
            quote = Quote(
                owner=actor,
                key=uuid4(),
                outlet=f.src,
                version=1,
                locale="en",
                lines=q.lines,
                total=q.total,
                expires=now() + timedelta(days=1),
            )
            db.add(quote)
            db.flush()
            sale_row = Order(
                owner=actor,
                key=uuid4(),
                quote_id=quote.id,
                state="paid",
                created=now(),
                expires=quote.expires,
            )
            db.add(sale_row)
            db.flush()
            db.add(
                Shipment(
                    order_id=sale_row.id,
                    outlet=f.src,
                    stage=stage,
                    version=4,
                    desk="Desk" if stage == "delivered" else None,
                    collector=actor if stage == "delivered" else None,
                    tracking="Track1",
                )
            )
        for state in ("reserved", "released"):
            db.add(
                Batch(
                    outlet=f.src,
                    source=UUID(f.order),
                    maker=actor,
                    sku="TEA1",
                    code="LOT-" + uuid4().hex,
                    size_g=100,
                    units=9,
                    rejects=1,
                    waste=30,
                    expiry=today() + timedelta(days=365),
                    state=state,
                    held=state == "released",
                    recalled=state == "released",
                )
            )
        for kind in sorted(set(routing.PROPOSALS.values())):
            for category in (
                ["agent", "trade", "franchise"]
                if kind in ("statement", "apply")
                else ["agent"]
            ):
                db.add(
                    Proposal(
                        outlet=f.src,
                        owner=owner,
                        maker=actor,
                        kind=kind,
                        state="posted",
                        amount=Decimal(10),
                        snapshot={
                            "kind": category,
                            "units": 2,
                            "terms": {"minimum": 1, "sku": "TEA1"},
                            "name": "Demo",
                            "territory": "North",
                            "sku": "TEA1",
                            "evidence": key(),
                        },
                        created=now(),
                        posted=now(),
                    )
                )
        db.add(
            Receipt(
                outlet=f.src,
                agent=UUID(agent),
                device="T1",
                client_id=uuid4(),
                shift=UUID(shift),
                cashier=actor,
                at=now(),
                offline=True,
                lines=[{"units": 2}],
                payload={},
                cash=Decimal(3200),
                electronic=Decimal(0),
                total=Decimal(3200),
                change=Decimal(0),
            )
        )
        for kind in ("guide", "course", "page"):
            db.add(
                Entry(
                    outlet=f.src,
                    kind=kind,
                    owner=actor,
                    state="published",
                    version=1,
                    details={"title": "Demo article", "body": "Sample"},
                    created=now(),
                )
            )
        for action in ("post", "match"):
            db.add(
                FinanceEvent(
                    outlet=f.src,
                    key=uuid4(),
                    actor=actor,
                    action=action,
                    command={},
                    details={"amount": "10", "matched": True},
                    at=now(),
                )
            )


def inputs(f: Flow, c: str) -> Row:
    sources = lookup(f, c)
    assert sources, c
    overrides = {
        "05-011": {"Free stock": "9"},
        "05-030": {"Sample allowance": "4"},
        "06-016": {"Open credit": "3000"},
        "08-004": {"Rejected kg": "0"},
        "06-026": {"Collected amount": "1600"},
        "07-013": {"Terminal response amount": "400"},
        "07-014": {"Card portion": "400", "QR portion": "0"},
        "07-019": {"Quantity": "1"},
        "08-011": {"Completed units": "1"},
        "08-015": {"Units": "1"},
        "08-021": {"Expected kg": "0.9"},
        "08-024": {"Isolated quantity": "9"},
        "08-025": {"Packed date": "2025-01-01"},
        "08-026": {"Accounted units": "9"},
        "09-013": {"Units picked": "1"},
        "09-015": {"Quantity": "1"},
        "11-009": {"Cash remitted": "1600"},
        "11-010": {"Returned units": "1"},
        "12-010": {"Allocated lines": "1"},
        "12-012": {"Gateway capture ID": sources[0]["id"]},
        "12-023": {"Agent": sources[0]["fields"].get("Tracked agent", "")},
    }
    source = sources[0]
    if c == "12-047":
        source = next((s for s in sources if "Pay period" in s["fields"]), source)
    if c == "07-027":
        source = next(s for s in sources if s["fields"]["Refunded to date"] == "0")
    data = draft(f, c, None, source, **overrides.get(c, {}))
    data["business_id"] = source["id"]
    data["evidence"] = policy.DIRECTORY["UX-" + c]["proof"] + " check"
    return data


def cases(f: Flow) -> list[Row]:
    fixtures(f)
    return [inputs(f, c) for c in sorted(routing.REFERENCES)]


def persisted(f: Flow, records: list[Row]) -> None:
    assert len(records) == len(routing.REFERENCES) == 101
    with Session(f.engine) as db:
        for data in records:
            saved = db.scalars(
                select(WorkspaceRecord).filter_by(outlet=f.src, code=data["code"])
            ).one()
            assert (
                saved.state == "approved"
                and saved.version == 3
                and saved.result is None
            )
            assert saved.maker != saved.reviewer and saved.reviewer
            assert saved.source == data["source"] and saved.fields == data["fields"]
            assert saved.assessment["allowed"] and saved.assessment["summary"]
            assert saved.assessment["source_id"] == data["business_id"]
            assert saved.evidence == data["evidence"]
            revisions = list(
                db.scalars(
                    select(Revision)
                    .filter_by(target=saved.id)
                    .order_by(Revision.version)
                )
            )
            assert [v.snapshot["state"] for v in revisions] == [
                "draft",
                "submitted",
                "approved",
            ]
            assert all(v.snapshot["source"] == saved.source for v in revisions)


def test_linked_reviews(flow: Flow) -> None:
    f = flow
    records = cases(f)
    for data in records:
        code = data["code"]
        src = data["source"]
        assert src["fields"], code
        endpoint = base(f) + "records"
        write(f, "outlets/" + f.dest + "/records", 2, 404, **data)
        write(
            f, endpoint, status=409, **{**data, "source": {**src, "version": "stale"}}
        )
        name = next(iter(src["fields"]))
        write(
            f,
            endpoint,
            status=409,
            **{**data, "fields": {**data["fields"], name: "forged"}},
        )
        item = write(f, endpoint, **data)
        expected = {
            "UX-07-027": "3200",
            "UX-07-023": "3200",
            "UX-07-014": "0",
            "UX-08-016": "0",
            "UX-12-047": "100",
            "UX-12-038": "0",
            "UX-10-006": "990",
        }
        if code in expected:
            assert item["assessment"]["amount"] == expected[code], (
                code,
                item["assessment"],
            )
        assert item["assessment"]["allowed"], (code, item["assessment"])
        submitted = step(f, item, "submit")
        step(f, submitted, "review", status=403, decision="approve")
        reviewed = step(f, submitted, "review", 1, decision="approve")
        step(f, reviewed, "apply", status=409)
        assert reviewed in get(f, endpoint + "?code=" + code)
    persisted(f, records)


def test_scoped_reference_access(flow: Flow) -> None:
    f = flow
    person = hire(f)
    for who in (1, 2, 3):
        get(f, base(f) + "workspaces/UX-12-047/sources", who, 403)
    data = inputs(f, "12-047")
    row = write(f, base(f) + "records", **data)
    submitted = step(f, row, "submit")
    op(f, "exit", person)
    step(f, submitted, "review", 1, 409, decision="approve")
    step(f, submitted, "review", 1, decision="reject")


def test_refresh_and_review_locks(flow: Flow) -> None:
    """FK reads may proceed during refresh, but competing writes must wait."""
    import pytest
    from sqlalchemy.exc import DBAPIError

    from app.features.identity.models import Account, BrowserSession
    from app.features.identity.service import authenticate

    with Session(flow.engine) as refresh, refresh.begin():
        manager = authenticate(refresh, flow.tokens[0])
        with Session(flow.engine) as review, review.begin():
            assert review.scalar(
                select(Account)
                .filter_by(id=manager.id)
                .with_for_update(read=True, key_share=True, nowait=True)
            )
        for query in (
            select(Account.id).filter_by(id=manager.id),
            select(BrowserSession.digest).filter_by(account=manager.id),
        ):
            with Session(flow.engine) as other, pytest.raises(DBAPIError) as conflict:
                other.scalar(query.with_for_update(nowait=True))
            assert getattr(conflict.value.orig, "sqlstate", None) == "55P03"
