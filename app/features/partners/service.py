from datetime import timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.service import published_pack
from app.features.governance import bonus, payout, settlement
from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, lock, now, today

from . import (
    bonuses,
    loyalty,
    network,
    payout_review,
    payouts,
    periods,
    reconciliation,
    rewards,
    royalties,
    trade,
)
from . import repository as repo
from . import settlements as funds
from .models import Agreement, Operation, Proposal
from .schemas import (
    AgentSample,
    Assist,
    Benefit,
    Commitment,
    Correction,
    Dispute,
    Draw,
    FollowUp,
    FranchisePayout,
    PartnerApplication,
    PartnerCommand,
    PartnerDecision,
    PartnerDesk,
    PartnerRequest,
    Preview,
    Prospect,
    Publication,
    ReturnSample,
    SalesBonus,
    Settlement,
    Statement,
    Terms,
    TradeOffer,
)


def desk(db: Session, actor: UUID, outlet: str, staff: bool) -> PartnerDesk:
    if staff:
        require(db, actor, outlet, *REVIEWERS, area="partners")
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
        adjustment = funds.adjustment(db, statement_row, requests)
        settlements.append(
            Settlement(
                statement=statement_row.id,
                deadline=statement_row.posted
                + timedelta(days=statement_row.snapshot["days"])
                if statement_row.posted and "days" in statement_row.snapshot
                else None,
                unresolved=sum(
                    (
                        r.amount
                        for r in requests
                        if r.kind == "dispute"
                        and r.parent == statement_row.id
                        and r.state in ("pending", "approved")
                    ),
                    Decimal(),
                ),
                original=statement_row.amount,
                adjustment=adjustment,
                net=statement_row.amount + adjustment,
            )
        )
    config = settlement.active(db, outlet)
    pay = payout.active(db, outlet)
    return PartnerDesk(
        monthly_bonus=bool(bonus.active(db, outlet)),
        bonus_months=[] if staff else bonuses.months(db, outlet, actor),
        royalty=None if staff else royalties.summary(db, contracts),
        payout=payouts.balance(db, outlet, actor, pay)
        if pay and not staff and any(a.kind == "agent" for a in contracts)
        else None,
        cycles=config.proposal.rules if config else None,
        loyalty=loyalty.statement(db, outlet, actor),
        sales=network.report(db, contracts),
        settlements=settlements,
        outlet=outlet,
        agreements=[
            network.contract_view(db, a)
            for a in contracts
            if staff or repo.enabled(db, a)
        ],
        requests=[
            PartnerRequest.model_validate(r)
            for r in requests
            if not r.kind.startswith("credit_")
        ],
        entries=[
            Benefit.model_validate(e)
            for e in repo.entries(db, outlet, owner)
            if not e.kind.startswith("bonus_basis")
        ],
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
    application = network.application(db, outlet, data)
    if data.active:
        active_account(db, data.owner)
        check(data.starts <= today() <= data.ends)
        if data.kind == "trade":
            published_pack(db, outlet, data.slug or "", data.sku)
            if old:
                exposure = trade.credit(db, old)
                check(data.credit >= exposure.outstanding + exposure.committed)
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

        if application:
            old.terms["territory"] = application.snapshot["territory"]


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
    if kind == "agent":
        pay = payout.active(db, outlet)
        if pay:
            check(not payouts.balance(db, outlet, owner, pay).adjustment_pending)
    config = settlement.active(db, outlet)
    if config:
        return periods.build(db, outlet, owner, kind, config)
    used = {
        id
        for r in repo.proposals(db, outlet, owner)
        if r.kind == "statement" and r.state == "posted"
        for id in r.snapshot["entries"]
    }
    kinds = (
        ("turnover", "royalty_preview")
        if kind == "franchise"
        else ("commission", "bonus", "monthly_bonus", "withdraw")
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
    if isinstance(
        data,
        (
            PartnerApplication,
            Publication,
            Prospect,
            FollowUp,
            AgentSample,
            ReturnSample,
            SalesBonus,
        ),
    ):
        return network.prepare(db, outlet, actor, data)
    if isinstance(data, TradeOffer):
        return trade.quote(db, outlet, actor, data)
    if isinstance(data, Assist):
        check(data.buyer != actor, 403)
        agent = repo.active(db, outlet, actor, "agent")
        check(network.contract_view(db, agent).visible)
        check(data.lead or not agent.terms.get("application"))
        if data.lead:
            check(
                network.lead(db, agent, data.lead).snapshot["buyer"] == str(data.buyer)
            )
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
                "revision": agent.version,
                "lead": str(data.lead) if data.lead else None,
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
    if isinstance(data, Correction):
        parent = repo.request(db, outlet, data.statement)
        check(
            parent.kind == "statement"
            and parent.state == "posted"
            and parent.owner != actor
        )
        config = settlement.active(db, outlet)
        if not config or not getattr(config.proposal.rules, data.kind + "s"):
            raise HTTPException(409)
        return repo.draft(
            db,
            outlet,
            actor,
            parent.owner,
            "adjust",
            {
                "reason": data.reason,
                "kind": data.kind,
                "account": parent.snapshot["kind"],
                "version": config.version,
            },
            data.amount,
            parent.id,
        )
    if isinstance(data, Draw):
        details: dict[str, Any] = {}
        if data.action == "withdraw":
            repo.active(db, outlet, actor, "agent")
            pay = payout.active(db, outlet)
            if pay:
                details = payouts.plan(db, outlet, actor, data.amount, pay)
        else:
            check(data.amount == int(data.amount), 422)
            policy = loyalty.check_draw(db, outlet, actor, data.amount)
        check(rewards.balance(db, outlet, actor, data.action) >= data.amount)
        return repo.draft(
            db,
            outlet,
            actor,
            actor,
            data.action,
            {
                "reason": data.reason,
                **details,
                **(
                    {"loyalty_version": policy.version}
                    if data.action == "redeem" and policy
                    else {}
                ),
            },
            data.amount,
        )
    if isinstance(data, FranchisePayout):
        return repo.draft(
            db,
            outlet,
            actor,
            data.owner,
            "settle",
            {"reason": data.reason},
            funds.amount(db, outlet, data.owner),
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
            and (parent.snapshot["kind"] == "franchise" or "days" in parent.snapshot)
        )
        repo.active(db, outlet, actor, parent.snapshot["kind"])
        if "days" in parent.snapshot:
            check(
                parent.posted
                and now() <= parent.posted + timedelta(days=parent.snapshot["days"])
            )
        fee = funds.claim_limit(db, parent)
        reserved = sum(
            r.amount
            for r in repo.proposals(db, outlet, actor)
            if r.parent == parent.id and r.kind == "dispute" and r.state != "rejected"
        )
        check(data.amount + reserved <= fee)
        return repo.draft(
            db,
            outlet,
            actor,
            actor,
            "dispute",
            {
                "reason": data.reason,
                **(
                    {"escalate": parent.snapshot["escalate"]}
                    if "days" in parent.snapshot
                    else {}
                ),
            },
            data.amount,
            parent.id,
        )
    if isinstance(data, PartnerDecision):
        return decide(db, outlet, actor, data)
    return trade.prepare(db, outlet, actor, data)


def decide(db: Session, outlet: str, actor: UUID, data: PartnerDecision) -> Proposal:
    row = repo.request(db, outlet, data.request)
    check(not row.kind.startswith("credit_"), 403)
    check(actor not in (row.maker, row.owner), 403)
    check(not (row.kind == "dispute" and "escalate" in row.snapshot), 403)
    if data.action == "reject":
        check(row.state in ("pending", "approved"))
        row.state = "rejected"
        row.reviewer = actor
        return row
    posting = data.action == "post"
    check(row.state == ("approved" if posting else "pending"))
    config = settlement.active(db, outlet)
    if config and posting and row.kind in ("settle", "withdraw", "statement", "adjust"):
        assert row.reviewer
        require(db, row.reviewer, outlet, *REVIEWERS, area="partners")
    if config and row.kind in ("settle", "withdraw", "statement"):
        reconciliation.ready(db, outlet, config)
    if row.kind in ("withdraw", "redeem"):
        active_account(db, row.owner)
    if row.kind in ("apply", "store", "bonus", "sample", "sample_return"):
        network.validate(db, row, posting, actor)
    elif row.kind == "assist":
        agent = repo.active(db, outlet, row.maker, "agent")
        check(
            row.snapshot.get("revision", agent.version) == agent.version
            and network.contract_view(db, agent).visible
        )
        if row.snapshot.get("lead"):
            network.lead(db, agent, UUID(row.snapshot["lead"]))
        active_account(db, row.owner)
    elif row.kind == "agreement":
        terms(db, outlet, Terms.model_validate(row.snapshot), posting)
    elif row.kind in ("withdraw", "redeem"):
        if row.kind == "withdraw":
            repo.active(db, outlet, row.owner, "agent")
            pay = payout.active(db, outlet)
            if pay:
                check(not posting, 403)
                payout_review.approve(db, actor, row, pay)
        else:
            policy = loyalty.check_draw(db, outlet, row.owner, row.amount)
            check(
                (policy.version if policy else 0)
                == row.snapshot.get("loyalty_version", 0)
            )
            # Configured redemptions require a verified basket and spend cap.
            check(not (posting and policy))
        check(rewards.balance(db, outlet, row.owner, row.kind, row.id) >= row.amount)
        if posting:
            rewards.append(db, outlet, row.owner, row.id, row.kind, -row.amount, 1)
    elif row.kind == "adjust":
        if not config or config.version != row.snapshot["version"]:
            raise HTTPException(409)
        check(getattr(config.proposal.rules, row.snapshot["kind"] + "s"))
        require(db, row.maker, outlet, "manager", area="partners")
        repo.active(db, outlet, row.owner, row.snapshot["account"])
        if posting:
            rewards.append(
                db,
                outlet,
                row.owner,
                row.id,
                row.snapshot["account"] + "_" + row.snapshot["kind"],
                row.amount if row.snapshot["kind"] == "credit" else -row.amount,
                config.version,
            )
    elif row.kind == "statement":
        snapshot, amount = statement(db, outlet, row.owner, row.snapshot["kind"])
        check(
            snapshot == {k: v for k, v in row.snapshot.items() if k != "reason"}
            and amount == row.amount
        )
    elif row.kind == "settle":
        check(row.amount == funds.amount(db, outlet, row.owner, row.id))
        if posting:
            agreement = repo.active(db, outlet, row.owner, "franchise")
            rewards.append(
                db,
                outlet,
                row.owner,
                row.id,
                "franchise_payment",
                -row.amount,
                agreement.version,
            )
    elif row.kind == "dispute":
        repo.active(db, outlet, row.owner, "franchise")
        assert row.parent
        parent = repo.request(db, outlet, row.parent)
        check(
            sum(
                r.amount
                for r in repo.proposals(db, outlet, row.owner)
                if r.parent == parent.id
                and r.kind == "dispute"
                and r.state != "rejected"
            )
            <= funds.fee(db, parent)
        )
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
        require(db, actor, outlet, *REVIEWERS, area="partners")
    elif not isinstance(
        data,
        (
            Draw,
            Commitment,
            Dispute,
            Assist,
            PartnerApplication,
            Publication,
            Prospect,
            FollowUp,
            AgentSample,
            ReturnSample,
            TradeOffer,
        ),
    ):
        require(db, actor, outlet, "manager", area="partners")
    if isinstance(data, PartnerDecision):
        lock(db, "outlet:" + outlet)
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
