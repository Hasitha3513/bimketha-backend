"""Reconcile outlets against the finance ledger and route independent dispute decisions."""

from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import settlement as policy
from app.features.governance.audit import record
from app.features.governance.roles import access, current
from app.features.inventory.commands import check, lock, now
from app.features.inventory.schemas import Command

from . import periods
from . import repository as repo
from . import settlements as funds
from .models import SettlementEvent as Event

Money = Annotated[Decimal, Field(max_digits=20, decimal_places=2)]


class Count(Command):
    action: Literal["reconcile", "confirm"]
    reference: UUID
    cash: Money
    cod: Money
    remitted: Money


class Decision(Command):
    action: Literal[
        "investigate", "accept", "decline", "escalate", "owner_accept", "owner_decline"
    ]
    reference: UUID


class Period(BaseModel):
    reference: UUID
    through: date
    cash: Decimal = Decimal(0)
    cod: Decimal = Decimal(0)
    remitted: Decimal = Decimal(0)
    entries: list[UUID] = Field(default_factory=list)
    preparer: UUID | None = None
    evidence: str | None = None


class Case(BaseModel):
    reference: UUID
    statement: UUID
    partner: UUID
    amount: Decimal
    reason: str
    investigation: str | None = None
    escalation: str | None = None
    actions: list[str]


class History(BaseModel):
    actor: UUID
    action: str
    reference: UUID
    reason: str
    created: datetime
    details: dict[str, Any]


class Desk(BaseModel):
    rules: policy.Rules | None = None
    role: str
    actor: UUID
    periods: list[Period] = Field(default_factory=list)
    disputes: list[Case] = Field(default_factory=list)
    history: list[History] = Field(default_factory=list)


def events(db: Session, outlet: str) -> dict[str, Event]:
    return {
        e.slot: e
        for e in db.scalars(
            select(Event).filter_by(outlet=outlet).order_by(Event.created)
        )
    }


def outstanding(
    db: Session, outlet: str, p: policy.Revision, log: dict[str, Event]
) -> list[Period]:
    from app.features.finance.statements import report

    done = {
        key
        for e in log.values()
        if e.command["action"] == "confirm"
        for key in e.details["entries"]
    }
    groups: dict[date, Period] = {}
    day = periods.today()
    for line in report(db, outlet).entries:
        through = periods.end(periods.local(line.posted), p.proposal.rules.cash)
        if through >= day or str(line.id) in done:
            continue
        sign = int(line.debit.lower() in ("drawer", "cash")) - int(
            line.credit.lower() in ("drawer", "cash")
        )
        transit = int(line.debit == "cod_in_transit") - int(
            line.credit == "cod_in_transit"
        )
        if not sign and not transit:
            continue
        if through not in groups:
            groups[through] = Period(reference=line.id, through=through)
        g = groups[through]
        g.entries.append(line.id)
        if line.source in ("settle_cod", "refund_cod"):
            g.remitted += sign * line.amount
        else:
            g.cash += sign * line.amount
            g.cod += transit * line.amount
    for g in groups.values():
        g.reference = uuid5(NAMESPACE_URL, str(p.id) + g.model_dump_json())
        prior = log.get("reconcile:" + str(g.reference))
        if prior:
            g.preparer = prior.actor
            g.evidence = prior.command["reason"]
    return list(groups.values())


def ready(db: Session, outlet: str, p: policy.Revision) -> None:
    check(not outstanding(db, outlet, p, events(db, outlet)))


def permissions(db: Session, actor: UUID, outlet: str) -> str:
    grant = current(db, actor, outlet)
    rights = access(db, grant)
    if (
        grant.role == "business_owner"
        and rights.get("partners") == "manager"
        and rights.get("finance") == "manager"
    ):
        return "owner"
    if rights.get("finance") == "manager":
        return (
            "both"
            if rights.get("partners") == "manager" and grant.role != "finance_officer"
            else "finance"
        )
    if rights.get("partners") == "manager":
        return "manager"
    raise HTTPException(403)


def desk(db: Session, actor: UUID, outlet: str) -> Desk:
    role = permissions(db, actor, outlet)
    lock(db, "outlet:" + outlet)
    lock(db, "partners:" + outlet)
    p = policy.active(db, outlet)
    result = Desk(actor=actor, role=role)
    if not p:
        return result
    result.rules = p.proposal.rules
    log = events(db, outlet)
    if role != "manager":
        result.periods = outstanding(db, outlet, p, log)
    result.history = [
        History(
            actor=e.actor,
            reference=e.command["reference"],
            reason=e.command["reason"],
            action=e.command["action"],
            created=e.created,
            details=e.details,
        )
        for e in reversed(log.values())
        if role != "manager" or e.target
    ]
    claims: dict[UUID, Decimal] = {}
    requests = repo.proposals(db, outlet)
    for r in requests:
        if r.kind == "dispute" and r.parent and r.state != "rejected":
            claims[r.parent] = claims.get(r.parent, Decimal()) + r.amount
    for r in requests:
        if (
            r.kind != "dispute"
            or r.state != "pending"
            or not r.parent
            or "escalate" not in r.snapshot
        ):
            continue
        inv = log.get("investigate:" + str(r.id))
        esc = log.get("escalate:" + str(r.id))
        choices: list[str] = []
        if r.owner != actor:
            if not inv and role != "manager":
                choices = ["investigate"]
            elif inv and actor != inv.actor:
                if esc and role == "owner" and actor != esc.actor:
                    choices = ["owner_accept", "owner_decline"]
                elif not esc and role in ("manager", "owner", "both"):
                    choices = ["escalate"]
                    if claims[r.parent] <= Decimal(r.snapshot["escalate"]):
                        choices.extend(["accept", "decline"])
        result.disputes.append(
            Case(
                reference=r.id,
                statement=r.parent,
                partner=r.owner,
                amount=r.amount,
                reason=r.snapshot["reason"],
                investigation=inv.command["reason"] if inv else None,
                escalation=esc.command["reason"] if esc else None,
                actions=choices,
            )
        )
    return result


def execute(db: Session, actor: UUID, outlet: str, cmd: Count | Decision) -> Desk:
    view = desk(db, actor, outlet)
    p = policy.active(db, outlet)
    if not p:
        raise HTTPException(409)
    data = cmd.model_dump(mode="json")
    prior = db.scalar(select(Event).filter_by(actor=actor, key=cmd.key))
    if prior:
        check(prior.outlet == outlet and prior.command == data)
        return view
    slot = cmd.action + ":" + str(cmd.reference)
    details: dict[str, Any] = {}
    target = None
    if isinstance(cmd, Count):
        g = next((v for v in view.periods if v.reference == cmd.reference), None)
        if not g:
            raise HTTPException(409)
        check((cmd.cash, cmd.cod, cmd.remitted) == (g.cash, g.cod, g.remitted))
        if cmd.action == "confirm":
            check(g.preparer and actor != g.preparer, 403)
        else:
            check(not g.preparer)
        details = g.model_dump(mode="json")
    else:
        case = next((v for v in view.disputes if v.reference == cmd.reference), None)
        if not case:
            raise HTTPException(404)
        check(cmd.action in case.actions, 403)
        r = repo.request(db, outlet, case.reference)
        target = r.id
        details = {"statement": str(case.statement), "amount": str(case.amount)}
        if cmd.action not in ("investigate", "escalate"):
            accepted = cmd.action in ("accept", "owner_accept")
            parent = repo.request(db, outlet, case.statement)
            if accepted:
                check(
                    funds.adjustment(db, parent, repo.proposals(db, outlet, r.owner))
                    + r.amount
                    <= funds.claim_limit(db, parent)
                )
                if parent.snapshot["kind"] == "agent":
                    from .rewards import append

                    append(
                        db, outlet, r.owner, r.id, "agent_credit", r.amount, p.version
                    )
            r.reviewer = actor
            r.state = "posted" if accepted else "rejected"
            r.posted = now() if accepted else None
    event = Event(
        actor=actor,
        outlet=outlet,
        key=cmd.key,
        slot=slot,
        command=data,
        policy=p.id,
        created=now(),
        target=target,
        details=details,
    )
    db.add(event)
    db.flush()
    record(db, actor, "d05." + cmd.action, event.id, outlet, cmd.reason)
    return desk(db, actor, outlet)
