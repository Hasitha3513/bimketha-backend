"""Previews never post or sign. Source-backed fields are checked at each boundary."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key, prepare, send
from test_partners import activate, handover, sale
from test_payments import get
from test_pos import bill, path, setup
from test_records import base, draft, lookup, step, write
from test_stage_d import cases

from app.features.records import assistance
from app.features.records.models import WorkspaceRecord

Row = dict[str, Any]


def preview(f: Flow, d: Row, who: int = 0, status: int = 200) -> Any:
    return send(
        f,
        base(f) + "workspaces/" + d["code"] + "/preview",
        who,
        status,
        fields=d["fields"],
        source=d.get("source"),
    )


def linked(f: Flow) -> list[Row]:
    shift = setup(f)
    send(f, path(f) + "/receipts", **bill(shift, cash="3000", electronic="400"))
    agent = activate(f, "agent", rate=5)
    handover(f, sale(f, agent))
    f.post(
        "warehouse",
        "order",
        supplier=f.vendor,
        slug="black",
        reference="OPEN",
        grams=100,
        cost="200",
    )
    result = []
    for code in assistance.GROUPS:
        sources = lookup(f, code)
        assert len(sources) == 1, (code, sources)
        src = sources[0]
        overrides: dict[str, Row] = {
            "05-002": {"Agent code": agent},
            "06-018": {"Physical count": "6"},
            "07-005": {"Scanned code": "TEA1"},
            "08-027": {"QR batch payload": f.code},
            "09-017": {"Picked expiry": "2098-06-01"},
            "12-040": {"Procurement budget": "500"},
        }
        result.append(draft(f, code, source=src, **overrides.get(code, {})))
    return result


def test_preview_scope(flow: Flow) -> None:
    specs = get(flow, base(flow) + "workspaces")
    ids = {r["code"] for r in specs if r["preview"]}
    assert len(ids) == 138
    assert {r["code"][3:] for r in specs if r["assistance"]} == assistance.GROUPS.keys()
    for row in cases(flow):
        if row["code"] in ids:
            response = preview(flow, row)
            assert response["allowed"] and response["summary"] == row["expected"]
            assert (
                response["supplied_fields"] == sorted(row["fields"])
                and not response["verified_fields"]
            )
    assert not get(flow, base(flow) + "records")
    preview(flow, draft(flow, "05-015"), status=422)
    preview(flow, draft(flow, "07-003"), status=422)
    for actor in (1, 2, 3):
        preview(flow, draft(flow, "06-018"), actor, 403)
        get(flow, base(flow) + "workspaces/UX-06-018/sources", actor, 403)


def test_assisted_reviews(flow: Flow) -> None:
    rows = linked(flow)
    assert len(rows) == 28
    for d in rows:
        source = d["source"]
        outcome = preview(flow, d)
        assert outcome["allowed"], (d["code"], outcome)
        assert (
            outcome["verified_fields"] == sorted(source["fields"])
            and outcome["verified_fields"]
        )
        assert outcome["supplied_fields"] == sorted(
            d["fields"].keys() - source["fields"].keys()
        )
        if d["code"] in ("UX-06-031", "UX-07-032"):
            assert d["fields"]["Transactions"] == "1" and outcome["summary"].endswith(
                "3,200 LKR"
            )
        if d["code"] == "UX-06-018":
            assert d["fields"]["Units"] == "6" and d["fields"]["Reserved units"] == "0"
        if d["code"] == "UX-05-016":
            assert d["fields"]["Gross commission"] == "80"
        saved = write(flow, base(flow) + "records", **d)
        sent = step(flow, saved, "submit")
        assert sent["assessment"]["summary"] == outcome["summary"]
        proof = {"summary": outcome["summary"], "evidence": d["evidence"]}
        approved = step(flow, sent, "review", 1, decision="approve", verification=proof)
        assert approved["source"] == source and not approved["result"]
    with Session(flow.engine) as db:
        records = list(db.scalars(select(WorkspaceRecord).filter_by(outlet=flow.src)))
        assert len(records) == 28 and all(
            r.state == "approved" and r.source for r in records
        )


def test_stale_and_forged(flow: Flow) -> None:
    f = flow
    f.release()
    source = lookup(f, "06-018")[0]
    mismatch = draft(f, "06-018", source=source)
    assert not preview(f, mismatch)["allowed"]
    row = draft(f, "06-018", source=source)
    row["fields"]["Physical count"] = "9"
    forged = row | {"fields": row["fields"] | {"Units": "900"}}
    preview(f, forged, status=409)
    write(f, base(f) + "records", status=409, **forged)
    preview(f, row | {"source": source | {"version": "invented"}}, status=409)
    saved = write(f, base(f) + "records", **row)
    sent = step(f, saved, "submit")
    other = write(
        f, base(f) + "records", **draft(f, "08-032", source=lookup(f, "08-032")[0])
    )
    send(f, "orders", status=201, quote_id=prepare(f), key=key())
    preview(f, row, status=409)
    step(f, other, "submit", status=409)
    step(
        f,
        sent,
        "review",
        1,
        409,
        decision="approve",
        verification={
            "summary": sent["assessment"]["summary"],
            "evidence": row["evidence"],
        },
    )
    assert lookup(f, "06-018")[0]["fields"]["Reserved units"] == "2"
    assert get(f, base(f) + "records?code=UX-06-018")[0]["state"] == "submitted"


def test_dispatch_source(flow: Flow) -> None:
    from test_delivery import home
    from test_delivery import step as ship

    order = home(flow)
    source = lookup(flow, "11-001")[0]
    assert source["fields"]["In transit"] == "1"
    row = draft(flow, "11-001", source=source)
    assert preview(flow, row)["supplied_fields"] == []
    ship(flow, order, 4, "deliver", proof="handover")
    preview(flow, row, status=409)
    updated = lookup(flow, "11-001")[0]
    assert (
        updated["fields"]["In transit"] == "0" and updated["fields"]["Delivered"] == "1"
    )


def test_no_pin_or_mutation(flow: Flow) -> None:
    row = draft(flow, "07-010")
    assert preview(flow, row)["allowed"]
    row["fields"]["Manager PIN"] = "do not record"
    preview(flow, row, status=422)
    write(flow, base(flow) + "records", status=422, **row)
    assert not get(flow, base(flow) + "records")


def test_prior_policy_snapshot() -> None:
    from app.features.records import policy, service

    previous = {
        "policy_version": "f6c24e7d7871fdccc99363cb2f01d4b6581375ab9f6bfd00657601383ae4c968",
        "summary": "same",
    }
    assert service.unchanged(previous, previous | {"policy_version": policy.VERSION})
    assert not service.unchanged(
        previous, previous | {"policy_version": policy.VERSION, "summary": "different"}
    )
    assert not service.unchanged(previous, previous | {"policy_version": "unknown"})
