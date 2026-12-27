"""Exhaustive negative checks for workspace paths without an apply command."""

from collections import Counter

from sqlalchemy import select
from sqlalchemy.orm import Session
from test_catalog import shop as shop  # noqa: PLC0414
from test_inventory import Flow
from test_inventory import flow as flow  # noqa: PLC0414
from test_orders import key
from test_records import base, draft, lookup, step, write

from app.features.records import policy
from app.features.records.models import Revision, WorkItem, WorkspaceRecord


def test_nonposting_paths(flow: Flow) -> None:
    path = base(flow) + "records"
    expected: dict[str, tuple[str, int]] = {}
    for code in policy.DIRECTORY:
        spec = policy.spec(code)
        if spec["action"]:
            continue
        data = draft(flow, code[3:])
        row = write(flow, path, **data)
        assert row["assessment"]["allowed"], code
        if spec["reference"]:
            write(flow, path, status=404, business_id=key(), **data)
            step(flow, row, "submit", status=409)
        elif spec["lookup"]:
            assert isinstance(lookup(flow, code[3:]), list), code
            step(flow, row, "submit", status=422)
        else:
            row = step(flow, row, "submit")
            step(flow, row, "review", status=403, decision="approve")
            row = step(
                flow,
                row,
                "review",
                1,
                decision="approve",
                verification={
                    "evidence": row["evidence"],
                    "summary": row["assessment"]["summary"],
                },
            )
            assert row["state"] == "approved", code
        step(flow, row, "apply", status=409)
        expected[code] = (
            ("approved", 3)
            if not (spec["lookup"] or spec["reference"])
            else ("draft", 1)
        )

    assert Counter(expected.values()) == {("approved", 3): 162, ("draft", 1): 128}
    with Session(flow.engine) as db:
        records = list(db.scalars(select(WorkspaceRecord).filter_by(outlet=flow.src)))
        assert len(records) == len(expected) == 290
        assert {r.code for r in records} == expected.keys()
        for record in records:
            assert (record.state, record.version) == expected[record.code], record.code
            assert record.result is None
            if record.state == "approved":
                assert record.reviewer and record.reviewer != record.maker
            history = list(
                db.scalars(
                    select(Revision)
                    .filter_by(target=record.id)
                    .order_by(Revision.version)
                )
            )
            assert [r.version for r in history] == list(range(1, record.version + 1))
            assert history[-1].snapshot["state"] == record.state
        assert not db.scalar(select(WorkItem).filter_by(outlet=flow.src))
