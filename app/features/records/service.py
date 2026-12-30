import csv
import io
from decimal import Decimal, DecimalException
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.boundaries import enforce
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, lock, today

from . import (
    actions,
    corrections,
    decisions,
    evidence,
    execution,
    observations,
    periods,
    plans,
    policy,
    routing,
    scenarios,
)
from . import repository as repo
from .models import Revision, WorkspaceRecord
from .schemas import (
    History,
    PreviewResult,
    RecordView,
    ReviewRecord,
    SaveRecord,
    Source,
    Versioned,
    WorksheetPreview,
)
from .sources import sources


def preview(
    db: Session, outlet: str, code: str, data: WorksheetPreview, actor: UUID
) -> PreviewResult:
    metadata = policy.spec(code)
    check(metadata["preview"], 422)
    check(not data.fields.get("Manager PIN"), 422)
    evidence.reject_personal_numbers(code[3:], data.fields)
    result = None
    if data.statement is not None:
        check(bool(data.source) and metadata["period"] == "reconcile", 422)
    if data.source and metadata["period"]:
        periods.verify(db, outlet, code, data.source, data.statement)
    elif data.source and (metadata["terms"] or metadata["assumptions"]):
        _, result = scenarios.calculate(db, outlet, code, data.fields, data.source)
    elif data.source and metadata["readings"]:
        observations.verify(db, outlet, code, data.source)
    elif data.source and metadata["registry"]:
        evidence.verify(db, outlet, code, actor, data.source, data.fields)
    elif data.source:
        check(metadata["assistance"] and data.source in sources(db, outlet, code))
    result = result or policy.assess(code, data.fields, data.source)
    linked = data.source.fields if data.source else {}
    return PreviewResult(
        allowed=result["allowed"],
        summary=result["summary"],
        policy_version=result["policy_version"],
        verified_fields=sorted(linked),
        supplied_fields=sorted(data.fields.keys() - linked.keys()),
    )


def unchanged(saved: dict[str, Any], current: dict[str, Any]) -> bool:
    # The only policy change between these exact bundles allows zero reservations.
    # Preserve existing reviews only when every recomputed result still agrees.
    if (
        saved.get("policy_version")
        == "f6c24e7d7871fdccc99363cb2f01d4b6581375ab9f6bfd00657601383ae4c968"
        and current.get("policy_version")
        == "cb8dd1e12f307351c6cb344c94f02c11d2eca20436c48edcd8335672168a047c"
    ):
        current = current | {"policy_version": saved["policy_version"]}
    return saved == current


def check_limit(db: Session, actor: UUID, row: WorkspaceRecord) -> None:
    f = row.fields
    try:
        if row.code == "UX-09-006":
            enforce(
                db,
                actor,
                row.outlet,
                "purchase",
                Decimal(f["Quantity"]) * Decimal(f["Unit cost"]),
            )
        elif row.code == "UX-06-015":
            enforce(
                db,
                actor,
                row.outlet,
                "purchase",
                Decimal(f["Units"]) * Decimal(f["Wholesale price"]),
            )
        elif row.code in ("UX-05-031", "UX-10-005"):
            percent = Decimal(row.options["discount"])
            if percent:
                enforce(db, actor, row.outlet, "discount", percent)
        elif row.code == "UX-13-010" or (
            row.code == "UX-13-004" and f.get("Debit account") == "Operating expense"
        ):
            enforce(db, actor, row.outlet, "expense", Decimal(f["Amount"]))
    except (DecimalException, ValueError, KeyError) as error:
        raise HTTPException(422) from error


def fresh(db: Session, row: WorkspaceRecord) -> None:
    source = Source.model_validate(row.source) if row.source else None
    metadata = policy.spec(row.code)
    current = None
    if metadata["reference"]:
        check(
            source
            and source == routing.reference(db, row.outlet, row.code, UUID(source.id))
        )
    elif source and metadata["period"]:
        periods.verify(
            db, row.outlet, row.code, source, row.options.get("Statement total")
        )
    elif source and (metadata["terms"] or metadata["assumptions"]):
        _, current = scenarios.calculate(db, row.outlet, row.code, row.fields, source)
    elif source and metadata["readings"]:
        observations.verify(db, row.outlet, row.code, source, row.options, row.id)
    elif source and metadata["registry"]:
        evidence.verify(db, row.outlet, row.code, row.maker, source, row.fields)
    elif source:
        check(source in sources(db, row.outlet, row.code))
    elif metadata["lookup"]:
        raise HTTPException(422)
    if source and row.code in ("UX-09-012", "UX-11-007"):
        check(row.evidence == source.id, 422)
    check(row.evidence and row.assessment["allowed"])
    check(
        unchanged(
            row.assessment, current or policy.assess(row.code, row.fields, source)
        )
    )
    if policy.spec(row.code)["action"]:
        if row.code != "UX-13-004" or row.options:
            check(set(row.options) == set(policy.ACTIONS[row.code[3:]].split()), 422)
        check(source or not policy.spec(row.code)["lookup"], 422)
    for user in {row.maker, row.assignee}:
        active_account(db, user)
        require(
            db,
            user,
            row.outlet,
            *(("manager",) if user == row.maker else REVIEWERS),
            area="records",
        )


def distinct(db: Session, row: WorkspaceRecord) -> None:
    for existing in repo.records(db, row.outlet, row.code):
        if existing.id == row.id or existing.state in (
            "archived",
            "rejected",
            "applied",
            "executed",
            "approved",
        ):
            continue
        check(
            (
                existing.assignee,
                existing.due,
                existing.source,
                existing.fields,
                existing.options,
            )
            != (row.assignee, row.due, row.source, row.fields, row.options)
        )


def command(
    db: Session,
    actor: UUID,
    action: str,
    data: SaveRecord | Versioned,
    outlet: str = "",
    id: UUID | None = None,
) -> RecordView:
    if id:
        outlet = repo.current(db, id).outlet
    cmd, old = repo.begin(db, actor, outlet, action, data, id)
    if id:
        row = repo.current(db, id)
        db.refresh(row)
    else:
        assert isinstance(data, SaveRecord)
        row = WorkspaceRecord(outlet=outlet, code=data.code, maker=actor)
    if row.code[3:] in ("07-003", "07-021", "07-022", "06-024", "06-025", "12-037"):
        lock(db, "pos:" + outlet)
    require(
        db,
        actor,
        outlet,
        *(
            REVIEWERS
            if action in ("review", "approve_reverse", "deny_reverse")
            or (action == "apply" and row.code == "UX-09-008")
            else ("manager",)
        ),
        area="records",
    )
    if old:
        return RecordView.model_validate(old.snapshot)
    if id:
        check(isinstance(data, Versioned) and row.version == data.version)
        row.version += 1
    if isinstance(data, SaveRecord):
        check(row.maker == actor, 403)
        check(not id or (row.state in ("draft", "rejected") and data.code == row.code))
        check(not data.fields.get("Manager PIN"), 422)
        assessment = None
        metadata = policy.spec(data.code)
        evidence.reject_personal_numbers(data.code[3:], data.fields)
        if metadata["readings"] and row.source:
            check(data.source and data.source.model_dump() == row.source)
        if data.source and metadata["readings"]:
            observations.verify(db, outlet, data.code, data.source, data.options, id)
        elif data.source and (metadata["terms"] or metadata["assumptions"]):
            check(not data.options, 422)
            _, assessment = scenarios.calculate(
                db, outlet, data.code, data.fields, data.source
            )
        elif metadata["registry"] and data.source:
            check(not data.options, 422)
            evidence.verify(db, outlet, data.code, actor, data.source, data.fields)
        elif metadata["registry"] and data.options:
            evidence.register(data.code[3:], data.options, data.fields)
        elif data.source and metadata["period"]:
            check(set(data.options) <= {"Statement total"}, 422)
            periods.verify(
                db, outlet, data.code, data.source, data.options.get("Statement total")
            )
        else:
            check(set(data.options) <= set(metadata["options"]), 422)
        if (
            data.source
            and not data.business_id
            and not metadata["period"]
            and not metadata["readings"]
            and not metadata["terms"]
            and not metadata["assumptions"]
            and not metadata["registry"]
        ):
            check(
                (metadata["lookup"] or metadata["assistance"])
                and data.source in sources(db, outlet, data.code)
            )
        source = data.source
        if data.business_id:
            check(metadata["reference"], 422)
            source = routing.reference(db, outlet, row.code, data.business_id)
            check(not data.source or data.source == source)
        row.fields = data.fields
        row.assessment = assessment or policy.assess(data.code, data.fields, source)
        row.source = source.model_dump() if source else None
        row.options = data.options
        row.assignee = data.assignee or actor
        require(db, row.assignee, outlet, *REVIEWERS, area="records")
        active_account(db, row.assignee)
        check(data.due >= today(), 422)
        row.due = data.due
        row.evidence = data.evidence
        row.reviewer = None
        row.state = "draft"
        distinct(db, row)
        db.add(row)
    elif action == "submit":
        check(row.maker == actor, 403)
        check(row.state == "draft")
        if row.code[3:] in plans.INPUTS and row.options:
            check(set(row.options) == set(plans.INPUTS[row.code[3:]]), 422)
        fresh(db, row)
        row.state = "submitted"
    elif isinstance(data, ReviewRecord):
        check(row.maker != actor and row.assignee in (row.maker, actor), 403)
        check(row.state == "submitted")
        if data.decision == "approve":
            fresh(db, row)
            check_limit(db, actor, row)
        decisions.sign_off(row, data, policy.spec(row.code))
        if data.decision == "approve" and "Evidence ID" in row.options:
            evidence.approve(db, row, actor)
        row.reviewer = actor
        row.state = "approved" if data.decision == "approve" else "rejected"
    elif action == "execute":
        check(actor == row.maker, 403)
        check(
            row.state == "approved" and row.code[3:] in plans.INPUTS and not row.result
        )
        check(row.reviewer and row.reviewer != actor and row.due >= today())
        assert row.reviewer
        active_account(db, row.reviewer)
        require(db, row.reviewer, outlet, *REVIEWERS, area="records")
        check_limit(db, row.reviewer, row)
        sign = row.assessment.get("signoff")
        check(sign and sign.get("scope") == "Proposal" and sign.get("prepared"))
        assert sign
        approval_version = sign["submitted_version"] + 1
        approved = db.scalar(
            select(Revision).filter_by(
                target=row.id, version=approval_version, actor=row.reviewer
            )
        )
        check(
            approved
            and approved.snapshot
            == RecordView.model_validate(row).model_dump(mode="json")
            | {"version": approval_version}
        )
        check(set(row.options) == set(plans.INPUTS[row.code[3:]]))
        check(
            unchanged(
                row.assessment,
                policy.assess(row.code, row.fields, None) | {"signoff": sign},
            )
            and row.assessment["allowed"]
        )
        try:
            row.result, outcome = execution.perform(db, row, data.reason)
        except (ValueError, DecimalException, OverflowError) as error:
            raise HTTPException(422) from error
        row.assessment = {**row.assessment, "execution": outcome}
        row.state = "executed"
    elif action == "apply":
        check(
            row.state == "approved" and row.reviewer and policy.spec(row.code)["action"]
        )
        check(actor == (row.reviewer if row.code == "UX-09-008" else row.maker), 403)
        assert row.reviewer
        active_account(db, row.reviewer)
        require(db, row.reviewer, outlet, *REVIEWERS, area="records")
        check_limit(db, row.reviewer, row)
        fresh(db, row)
        try:
            row.result = actions.apply(db, actor, row, data.reason)
        except (ValueError, DecimalException, OverflowError) as error:
            raise HTTPException(422) from error
        db.flush()
        routing.verify_effect(db, outlet, row.code, row.result, row.id)
        row.state = "applied"
    elif action.endswith("_reverse") or action == "reverse":
        corrections.change(db, row, actor, action, data.reason)
    elif action == "withdraw":
        check(row.maker == actor, 403)
        check(row.state == "submitted")
        row.state = "draft"
    elif action == "archive":
        check(
            row.maker == actor
            and row.state in ("draft", "rejected", "approved", "applied", "executed")
        )
        row.archived_from = row.state
        row.state = "archived"
    else:
        check(action == "restore" and row.maker == actor and row.state == "archived")
        assert row.archived_from
        check(not (row.archived_from == "approved" and "Evidence ID" in row.options))
        row.state = row.archived_from
        row.archived_from = None
        distinct(db, row)
    db.flush()
    view = RecordView.model_validate(row)
    repo.finish(db, actor, cmd, view)
    return view


def can_read(row: WorkspaceRecord, actor: UUID, role: str) -> bool:
    if (row.code[3:] in evidence.RESTRICTED or row.code[3:] in evidence.LIVE) and (
        row.source or "Evidence ID" in row.options
    ):
        return (
            row.maker == actor
            or row.reviewer == actor
            or (row.state == "submitted" and row.assignee in (row.maker, actor))
        )
    if role == "manager" or row.code not in {
        "UX-06-009",
        "UX-06-010",
        "UX-06-044",
        "UX-08-014",
        "UX-12-047",
        "UX-12-048",
    }:
        return True
    return (
        row.state == "submitted" and row.assignee in (row.maker, actor)
    ) or row.state == "reversal_requested"


def history(db: Session, actor: UUID, id: UUID) -> list[History]:
    row = repo.current(db, id)
    grant = require(db, actor, row.outlet, *REVIEWERS, area="records")
    check(can_read(row, actor, grant.role), 403)
    return [
        History(
            actor=r.actor,
            at=r.at,
            action=r.command["action"],
            reason=r.command["data"]["reason"],
            snapshot=RecordView.model_validate(r.snapshot),
        )
        for r in db.scalars(
            select(Revision).where(Revision.target == id).order_by(Revision.version)
        )
    ]


def export(rows: list[WorkspaceRecord]) -> str:
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(
        [
            "id",
            "code",
            "version",
            "state",
            "assignee",
            "due",
            "evidence",
            "field",
            "value",
            "result",
        ]
    )

    def safe(value: str) -> str:
        return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value

    for row in rows:
        for name, value in row.fields.items():
            writer.writerow(
                [
                    row.id,
                    row.code,
                    row.version,
                    row.state,
                    row.assignee,
                    row.due,
                    safe(row.evidence),
                    safe(name),
                    safe(value),
                    row.result,
                ]
            )
    return output.getvalue()
