from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, lock, now, today

from . import repository as repo
from . import rewards, trade
from .models import Agreement, Operation, Proposal
from .schemas import (
    Assist,
    Benefit,
    Commitment,
    ContractView,
    Dispute,
    Draw,
    PartnerCommand,
    PartnerDecision,
    PartnerDesk,
    PartnerRequest,
    Preview,
    Settlement,
    Statement,
    Terms,
)


def desk(db: Session, actor: UUID, outlet: str, staff: bool) -> PartnerDesk:
    if staff:
        require(db, actor, outlet, *REVIEWERS)
    lock(db, "partners:" + outlet)
    owner = None if staff else actor
    stmt = select(Agreement).where(Agreement.outlet == outlet)
    if owner:
        stmt = stmt.where(Agreement.owner == owner)
    contracts = list(db.scalars(stmt))
    requests = repo.proposals(db, outlet, owner)
    settlements = []
    for statement_row in requests:
        if statement_row.kind != "statement" or statement_row.state != "posted":
            continue
        adjustment = sum(
            (
                r.amount
                for r in requests
                if r.parent == statement_row.id
                and r.kind == "dispute"
                and r.state == "posted"
            ),
            Decimal(0),
        )
        settlements.append(
            Settlement(
                statement=statement_row.id,
                original=statement_row.amount,
                adjustment=adjustment,
                net=statement_row.amount + adjustment,
            )
        )
    return PartnerDesk(
        settlements=settlements,
        outlet=outlet,
        agreements=[
            ContractView.model_validate(a)
            for a in contracts
            if staff or repo.enabled(db, a)
        ],
        requests=[PartnerRequest.model_validate(r) for r in requests],
        entries=[Benefit.model_validate(e) for e in repo.entries(db, outlet, owner)],
        credit=[
            trade.credit(db, a)
            for a in contracts
            if a.kind == "trade" and (staff or repo.enabled(db, a))
        ],
        available=rewards.balance(db, outlet, actor, "withdraw"),
        points=rewards.balance(db, outlet, actor, "redeem"),
        pending=rewards.pending(db, outlet, actor),
    )


def terms(db: Session, outlet: str, data: Terms, apply: bool) -> None:
    old = repo.contract(db, outlet, data.owner, data.kind)
    check(data.version == (old.version if old else 0))
    if data.active:
        active_account(db, data.owner)
        check(data.starts <= today() <= data.ends)
        if data.kind == "trade":
            published_pack(db, outlet, data.slug or "", data.sku)
        if data.kind == "franchise":
            check(
                not db.scalar(
                    select(Agreement.id).where(
                        Agreement.kind == "franchise",
                        Agreement.active,
                        Agreement.outlet == outlet,
                        Agreement.owner != data.owner,
                    )
                )
            )
    else:
        check(old and old.active)
    if not apply:
        return
    if not old:
        old = Agreement(id=uuid4(), outlet=outlet, owner=data.owner, kind=data.kind)
        db.add(old)
    old.version = data.version + 1
    old.active = data.active
    if data.active:
        old.starts = data.starts
        old.ends = data.ends
        old.terms = data.model_dump(
            mode="json",
            exclude={"action", "owner", "version", "key", "reason", "active"},
        )


def preview(db: Session, outlet: str, actor: UUID, data: Preview) -> Proposal:
    check(data.starts <= data.ends, 422)
    base = data.base
    amount = Decimal(0)
    if data.starts <= data.as_of <= data.ends:
        if data.mode == "threshold":
            amount = data.bonus if base >= data.threshold else Decimal(0)
        elif data.mode == "progressive":
            amount = (
                min(base, data.threshold) * data.rate
                + max(Decimal(0), base - data.threshold) * data.upper
            ) / 100
        elif data.mode == "inclusive":
            amount = base * data.rate / (100 + data.rate)
        elif data.mode != "exempt":
            amount = base * data.rate / 100
    amount = rewards.money(amount)
    snapshot = data.model_dump(mode="json")
    snapshot["net"] = str(base - amount if data.mode == "inclusive" else base)
    snapshot["total"] = str(base + amount if data.mode == "exclusive" else base)
    row = repo.draft(db, outlet, actor, actor, "preview", snapshot, amount)
    row.state = "preview"
    return row


def statement(
    db: Session, outlet: str, owner: UUID, kind: str
) -> tuple[dict[str, Any], Decimal]:
    repo.active(db, outlet, owner, kind)
    used = {
        id
        for r in repo.proposals(db, outlet, owner)
        if r.kind == "statement" and r.state == "posted"
        for id in r.snapshot["entries"]
    }
    kinds = (
        ("turnover", "royalty_preview")
        if kind == "franchise"
        else ("commission", "withdraw")
    )
    rows = [
        e
        for e in repo.entries(db, outlet, owner)
        if e.kind.removesuffix("_reversal") in kinds and str(e.id) not in used
    ]
    check(rows)
    return {"kind": kind, "entries": [str(e.id) for e in rows]}, sum(
        (e.amount for e in rows), Decimal(0)
    )


def create(db: Session, actor: UUID, outlet: str, data: PartnerCommand) -> Proposal:
    if isinstance(data, Assist):
        check(data.buyer != actor, 403)
        agent = repo.active(db, outlet, actor, "agent")
        active_account(db, data.buyer)
        published_pack(db, outlet, data.slug, data.sku)
        return repo.draft(
            db,
            outlet,
            actor,
            data.buyer,
            "assist",
            {
                "slug": data.slug,
                "sku": data.sku,
                "units": data.units,
                "ref": str(agent.id),
                "reason": data.reason,
            },
        )
    if isinstance(data, Terms):
        terms(db, outlet, data, False)
        return repo.draft(
            db, outlet, actor, data.owner, "agreement", data.model_dump(mode="json")
        )
    if isinstance(data, Preview):
        return preview(db, outlet, actor, data)
    if isinstance(data, Draw):
        if data.action == "withdraw":
            repo.active(db, outlet, actor, "agent")
        else:
            check(data.amount == int(data.amount), 422)
        check(rewards.balance(db, outlet, actor, data.action) >= data.amount)
        return repo.draft(
            db, outlet, actor, actor, data.action, {"reason": data.reason}, data.amount
        )
    if isinstance(data, Statement):
        check(
            not any(
                r.kind == "statement"
                and r.state in ("pending", "approved")
                and r.snapshot["kind"] == data.kind
                for r in repo.proposals(db, outlet, data.owner)
            )
        )
        snapshot, amount = statement(db, outlet, data.owner, data.kind)
        snapshot["reason"] = data.reason
        return repo.draft(db, outlet, actor, data.owner, "statement", snapshot, amount)
    if isinstance(data, Dispute):
        parent = repo.request(db, outlet, data.statement)
        check(parent.owner == actor, 404)
        check(
            parent.kind == "statement"
            and parent.state == "posted"
            and parent.snapshot["kind"] == "franchise"
        )
        repo.active(db, outlet, actor, "franchise")
        fee = -sum(
            e.amount
            for e in repo.entries(db, outlet, actor)
            if str(e.id) in parent.snapshot["entries"]
            and e.kind.startswith("royalty_preview")
        )
        reserved = sum(
            r.amount
            for r in repo.proposals(db, outlet, actor)
            if r.parent == parent.id and r.state != "rejected"
        )
        check(data.amount + reserved <= fee)
        return repo.draft(
            db,
            outlet,
            actor,
            actor,
            "dispute",
            {"reason": data.reason},
            data.amount,
            parent.id,
        )
    if isinstance(data, PartnerDecision):
        return decide(db, outlet, actor, data)
    return trade.prepare(db, outlet, actor, data)


def decide(db: Session, outlet: str, actor: UUID, data: PartnerDecision) -> Proposal:
    row = repo.request(db, outlet, data.request)
    check(actor not in (row.maker, row.owner), 403)
    if data.action == "reject":
        check(row.state in ("pending", "approved"))
        row.state = "rejected"
        row.reviewer = actor
        return row
    posting = data.action == "post"
    check(row.state == ("approved" if posting else "pending"))
    if row.kind in ("withdraw", "redeem"):
        active_account(db, row.owner)
    if row.kind == "assist":
        repo.active(db, outlet, row.maker, "agent")
        active_account(db, row.owner)
    elif row.kind == "agreement":
        terms(db, outlet, Terms.model_validate(row.snapshot), posting)
    elif row.kind in ("withdraw", "redeem"):
        if row.kind == "withdraw":
            repo.active(db, outlet, row.owner, "agent")
        check(rewards.balance(db, outlet, row.owner, row.kind, row.id) >= row.amount)
        if posting:
            rewards.append(db, outlet, row.owner, row.id, row.kind, -row.amount, 1)
    elif row.kind == "statement":
        snapshot, amount = statement(db, outlet, row.owner, row.snapshot["kind"])
        check(snapshot["entries"] == row.snapshot["entries"] and amount == row.amount)
    elif row.kind == "dispute":
        repo.active(db, outlet, row.owner, "franchise")
    else:
        trade.validate(db, row)
    if posting:
        row.posted = now()
        row.state = "posted"
    else:
        row.reviewer = actor
        row.state = "approved"
    return row


def command(
    db: Session, actor: UUID, outlet: str, data: PartnerCommand
) -> PartnerRequest:
    if isinstance(data, (PartnerDecision, Preview)):
        require(db, actor, outlet, *REVIEWERS)
    elif not isinstance(data, (Draw, Commitment, Dispute, Assist)):
        require(db, actor, outlet, "manager")
    lock(db, "partners:" + outlet)
    payload = data.model_dump(mode="json")
    old = db.get(Operation, (actor, data.key))
    if old:
        check(old.outlet == outlet and old.payload == payload)
        return PartnerRequest.model_validate(old.result)
    row = create(db, actor, outlet, data)
    db.flush()
    result = PartnerRequest.model_validate(row)
    db.add(
        Operation(
            actor=actor,
            key=data.key,
            outlet=outlet,
            payload=payload,
            result=result.model_dump(mode="json"),
            at=now(),
        )
    )
    record(db, actor, "partners." + data.action, row.id, outlet, data.reason)
    return result
