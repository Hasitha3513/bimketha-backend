from datetime import date
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, now, today
from app.features.partners.repository import active

from . import repository as repo
from .domain import evaluate
from .models import CommercialLog
from .schemas import (
    MODES,
    SCOPES,
    SUBJECTS,
    Calculation,
    CommercialCommand,
    CommercialEvent,
    CommercialPlan,
    CommercialReview,
    CommercialSample,
    CommercialStatement,
    Freeze,
    PolicyDesk,
    Propose,
)

STAFF = ("manager", "reviewer")


def desk(
    db: Session, actor: UUID, outlet: str, decision: str, as_of: date | None = None
) -> PolicyDesk:
    grant = require(db, actor, outlet, *STAFF, area="commercial")
    title, fields = SUBJECTS[decision]
    when = as_of or today()
    events = [
        CommercialEvent.model_validate(r) for r in repo.history(db, outlet, decision)
    ]
    effective = next(
        (
            e.id
            for e in events
            if decision not in MODES
            and e.action == "apply"
            and e.plan.starts <= when <= e.plan.ends
        ),
        None,
    )
    return PolicyDesk(
        as_of=when,
        effective_guidance=effective,
        actor=actor,
        role=grant.role,
        title=title,
        fields=fields,
        modes=MODES.get(decision, ["guidance"]),
        scopes=SCOPES.get(decision, ["all"]),
        events=events,
    )


def subject_id(value: str) -> UUID:
    try:
        return UUID(value)
    except ValueError:
        raise HTTPException(422) from None


def assignment(db: Session, outlet: str, plan: CommercialPlan) -> None:
    if plan.scope == "outlet":
        check(plan.target == outlet, 422)
    if plan.target and plan.scope in ("agent", "franchise"):
        lock(db, "partners:" + outlet)
        active(db, outlet, subject_id(plan.target), plan.scope)


def current_grant(db: Session, row: CommercialLog, *roles: str) -> None:
    active_account(db, row.actor)
    check(
        require(db, row.actor, row.outlet, *roles, area="commercial").id
        == row.grant_id,
        403,
    )


def choose(
    db: Session, outlet: str, decision: str, rows: list[CommercialLog], data: Freeze
) -> CommercialLog:
    check(decision in MODES, 422)
    subject = data.subject
    if decision != "D03":
        check(not data.product and not data.category, 422)
        account = subject_id(subject)
        subject = str(account)
        lock(db, "partners:" + outlet)
        a = active(db, outlet, account, "agent" if decision == "D01" else "franchise")
        check(a.starts <= data.period_start <= data.sample.day <= a.ends)
    else:
        check(data.period_start == data.sample.day, 422)
    scopes = {
        "all": None,
        "agent": subject,
        "franchise": subject,
        "outlet": outlet,
        "invoice": subject,
        "product": data.product,
        "category": data.category,
    }
    matches = []
    for row in rows:
        if row.action == "freeze":
            previous = Freeze.model_validate(row.snapshot)
            same = (
                previous.subject == subject
                if decision == "D03"
                else subject_id(previous.subject) == account
            )
            if same:
                check(
                    decision != "D03"
                    and (
                        previous.sample.day < data.period_start
                        or data.sample.day < previous.period_start
                    )
                )
        if row.action == "apply":
            plan = CommercialPlan.model_validate(row.plan)
            if (
                plan.starts <= data.sample.day <= plan.ends
                and scopes[plan.scope] == plan.target
            ):
                matches.append((SCOPES[decision].index(plan.scope), row.version, row))
    check(matches)
    winner = max(matches, key=lambda x: x[:2])[2]
    check(winner.id == data.target)
    chosen = CommercialPlan.model_validate(winner.plan)
    check(chosen.starts <= data.period_start)
    if decision == "D01" or chosen.mode in ("fixed", "combined"):
        check(data.period_start.replace(day=1) == data.sample.day.replace(day=1))
    return winner


def command(
    db: Session, actor: UUID, outlet: str, decision: str, data: CommercialCommand
) -> CommercialEvent:
    lock(db, "commercial:" + outlet)
    roles = STAFF if data.action in ("approve", "reject") else ("manager",)
    grant = require(db, actor, outlet, *roles, area="commercial")
    payload = data.model_dump(mode="json")
    old = db.scalar(
        select(CommercialLog).where(
            CommercialLog.actor == actor, CommercialLog.key == data.key
        )
    )
    if old:
        check(
            old.outlet == outlet and old.decision == decision and old.payload == payload
        )
        return CommercialEvent.model_validate(old)
    rows = repo.history(db, outlet, decision)
    check(data.version == (rows[0].version if rows else 0))
    latest = next((r for r in rows if r.action != "freeze"), None)
    uid = uuid4()
    row = CommercialLog(
        id=uid,
        actor=actor,
        grant_id=grant.id,
        outlet=outlet,
        key=data.key,
        decision=decision,
        action=data.action,
        version=data.version + 1,
        revision=uid,
        payload=payload,
        at=now(),
        reason=data.reason,
    )
    if isinstance(data, Propose):
        check(data.plan.decision == decision, 422)
        check(not latest or latest.action not in ("submit", "approve"))
        assignment(db, outlet, data.plan)
        row.plan = data.plan.model_dump(mode="json")
        check(
            not latest
            or row.plan != latest.plan
            or latest.action in ("reject", "withdraw")
        )
        row.source = latest.id if latest else None
    elif isinstance(data, Freeze):
        selected = choose(db, outlet, decision, rows, data)
        row.revision = selected.revision
        row.source = selected.id
        row.plan = selected.plan
        row.snapshot = payload
        if decision != "D03":
            row.snapshot = {**payload, "subject": str(subject_id(data.subject))}
        row.calculation = evaluate(
            CommercialPlan.model_validate(row.plan), data.sample
        ).model_dump(mode="json")
    else:
        transition(db, rows, latest, row, data)
    db.add(row)
    record(db, actor, "commercial." + data.action, uid, outlet, data.reason)
    return CommercialEvent.model_validate(row)


def transition(
    db: Session,
    rows: list[CommercialLog],
    latest: CommercialLog | None,
    row: CommercialLog,
    data: CommercialReview,
) -> None:
    source = next((r for r in rows if r.id == data.target), None)
    if not source:
        raise HTTPException(404)
    row.source = source.id
    row.plan = source.plan
    row.evidence = data.evidence
    if data.action == "restore":
        check(
            source.action in ("draft", "restore", "apply")
            and latest
            and latest.action not in ("submit", "approve")
        )
        assignment(db, row.outlet, CommercialPlan.model_validate(source.plan))
        return
    check(source == latest)
    maker = next(r for r in rows if r.id == source.revision)
    row.revision = maker.id
    if data.action == "submit":
        check(source.action in ("draft", "restore"))
        check(maker.actor == row.actor and maker.grant_id == row.grant_id, 403)
    elif data.action == "withdraw":
        check(source.action in ("approve", "submit"))
    elif data.action in ("approve", "reject"):
        check(source.action == "submit")
        check(maker.actor != row.actor, 403)
        if data.action == "approve":
            current_grant(db, maker, "manager")
    else:
        check(source.action == "approve")
        check(row.actor != source.actor, 403)
        current_grant(db, source, *STAFF)
        current_grant(db, maker, "manager")
        assignment(db, row.outlet, CommercialPlan.model_validate(source.plan))


def adjustment(
    db: Session,
    actor: UUID,
    outlet: str,
    decision: str,
    target: UUID,
    refund: CommercialSample,
) -> Calculation:
    require(db, actor, outlet, *STAFF, area="commercial")
    row = db.get(CommercialLog, target)
    if (
        not row
        or row.outlet != outlet
        or row.decision != decision
        or row.action != "freeze"
    ):
        raise HTTPException(404)
    sample = Freeze.model_validate(row.snapshot).sample
    check(sample.base == refund.base and sample.day == refund.day)
    return evaluate(CommercialPlan.model_validate(row.plan), refund)


def statements(
    db: Session, actor: UUID, outlet: str, decision: str
) -> list[CommercialStatement]:
    check(decision in ("D01", "D02"), 404)
    lock(db, "partners:" + outlet)
    active(db, outlet, actor, "agent" if decision == "D01" else "franchise")
    rows = db.scalars(
        select(CommercialLog)
        .where(
            CommercialLog.outlet == outlet,
            CommercialLog.decision == decision,
            CommercialLog.action == "freeze",
            CommercialLog.snapshot["subject"].astext == str(actor),
        )
        .order_by(CommercialLog.version.desc())
    )
    result = []
    for row in rows:
        frozen = Freeze.model_validate(row.snapshot)
        result.append(
            CommercialStatement(
                revision=row.revision,
                name=row.plan["name"],
                start=frozen.period_start,
                end=frozen.sample.day,
                result=Calculation.model_validate(row.calculation),
            )
        )
    return result
