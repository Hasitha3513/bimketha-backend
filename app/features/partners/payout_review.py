"""Authenticated finance desk. Transfer references represent sandbox postings only."""

from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import payout, settlement
from app.features.governance.audit import record
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock

from . import payouts, reconciliation, rewards
from . import repository as repo
from .models import Agreement, Entry, Proposal
from .models import PayoutEvent as Event
from .payout_view import Account, Control, Desk, History, Payee, Request, Transfer


def desk(db: Session, actor: UUID, outlet: str) -> Desk:
    role = reconciliation.permissions(db, actor, outlet)
    lock(db, "outlet:" + outlet)
    lock(db, "partners:" + outlet)
    config = payout.active(db, outlet)
    view = Desk(
        actor=actor,
        finance=role != "manager",
        manager=role != "finance",
        active=bool(config),
    )
    if not config:
        return view
    for agreement in db.scalars(
        select(Agreement).filter_by(outlet=outlet, kind="agent")
    ):
        owner = agreement.owner
        log = payouts.events(db, outlet, owner)
        bank = payouts.payee(log)
        state = payouts.balance(db, outlet, owner, config)
        requests = []
        for r in repo.proposals(db, outlet, owner):
            if r.kind != "withdraw" or r.state not in ("approved", "pending"):
                continue
            checked = next(
                (
                    e.actor
                    for e in log
                    if e.target == r.id and e.action == "finance_check"
                ),
                None,
            )
            try:
                payouts.validate(db, r, config)
                current = True
            except HTTPException:
                current = False
            requests.append(
                Request(
                    id=r.id,
                    amount=r.amount,
                    state=r.state,
                    checked_by=checked,
                    reviewer=r.reviewer,
                    current=current,
                )
            )
        view.accounts.append(
            Account(
                balance=state,
                payee=bank.command["reference"] if bank else None,
                requests=requests,
            )
        )
        view.history.extend(
            History(
                owner=owner,
                actor=e.actor,
                target=e.target,
                action=e.action,
                reason=e.command["reason"],
                reference=e.command.get("reference"),
                created=e.created,
            )
            for e in log
        )
    view.history.sort(key=lambda e: e.created, reverse=True)
    return view


def approve(db: Session, actor: UUID, row: Proposal, p: payout.Revision) -> None:
    active_account(db, actor)
    check(reconciliation.permissions(db, actor, row.outlet) != "finance", 403)
    verified = payouts.checked(db, row)
    check(verified.actor not in (row.owner, actor), 403)
    active_account(db, verified.actor)
    check(reconciliation.permissions(db, verified.actor, row.outlet) != "manager", 403)
    payouts.validate(db, row, p)


def execute(
    db: Session, actor: UUID, outlet: str, cmd: Payee | Control | Transfer
) -> Desk:
    check(reconciliation.permissions(db, actor, outlet) != "manager", 403)
    lock(db, "outlet:" + outlet)
    lock(db, "partners:" + outlet)
    p = payout.active(db, outlet)
    if not p:
        raise HTTPException(409)
    data = cmd.model_dump(mode="json")
    prior = db.scalar(select(Event).filter_by(actor=actor, key=cmd.key))
    if prior:
        check(prior.outlet == outlet and prior.command == data)
        return desk(db, actor, outlet)
    slot = None
    if isinstance(cmd, Payee):
        owner = cmd.target
        check(actor != owner, 403)
        repo.active(db, outlet, owner, "agent")
        bank = payouts.payee(payouts.events(db, outlet, owner))
        if cmd.action == "verify_payee":
            check(not bank)
            check(
                cmd.reference
                and cmd.reference.startswith("PAYEE-")
                and len(cmd.reference) > 6,
                422,
            )
        else:
            check(bank and not cmd.reference)
    elif isinstance(cmd, Transfer) or cmd.action == "finance_check":
        r = repo.request(db, outlet, cmd.target)
        owner = r.owner
        check(actor != owner, 403)
        check(r.kind == "withdraw")
        active_account(db, owner)
        payouts.validate(db, r, p)
        terms = settlement.active(db, outlet)
        if terms:
            reconciliation.ready(db, outlet, terms)
        if isinstance(cmd, Transfer):
            from .periods import local

            check(r.state == "approved" and r.reviewer)
            assert r.reviewer
            check(actor != r.reviewer, 403)
            approve(db, r.reviewer, r, p)
            posted = payouts.now()
            check(local(posted).weekday() == p.proposal.rules.weekday)
            slot = "transfer:" + cmd.reference
            check(not db.scalar(select(Event.id).filter_by(outlet=outlet, slot=slot)))
            r.state = "posted"
            r.posted = posted
            rewards.append(
                db,
                outlet,
                owner,
                r.id,
                "withdraw",
                -r.amount,
                p.version,
                payout_id=p.id,
            )
        else:
            check(r.state == "pending")
            slot = "check:" + str(r.id)
            check(not db.scalar(select(Event.id).filter_by(outlet=outlet, slot=slot)))
    else:
        line = db.get(Entry, cmd.target)
        if not line or line.kind != "commission" or line.outlet != outlet:
            raise HTTPException(404)
        owner = line.owner
        check(owner != actor, 403)
        b = payouts.balance(db, outlet, owner, p)
        earning = next(e for e in b.earnings if e.entry == line.id)
        if cmd.action == "review_reversal":
            check(earning.reversal_review)
            slot = "review:" + str(line.id)
        elif cmd.action == "review_hold":
            check(earning.review_due)
        else:
            check(
                earning.status not in ("reversed", "paid")
                and earning.held == (cmd.action != "hold")
            )
    event = Event(
        actor=actor,
        owner=owner,
        policy=p.id,
        outlet=outlet,
        key=cmd.key,
        target=cmd.target,
        action=cmd.action,
        slot=slot,
        command=data,
        created=payouts.now(),
    )
    db.add(event)
    db.flush()
    record(db, actor, "d04." + cmd.action, event.id, outlet, cmd.reason)
    return desk(db, actor, outlet)
