"""Owner decisions for a finance-verified wholesale account or a single sale."""

from datetime import timedelta
from decimal import Decimal
from typing import Literal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import wholesale as policy
from app.features.governance.audit import record
from app.features.identity.schemas import Name
from app.features.inventory.commands import check, lock, now, today
from app.features.inventory.schemas import Command

from . import reconciliation
from . import repository as repo
from .models import Agreement, Operation, Proposal
from .schemas import Amount, CreditView, PartnerRequest


class Request(Command):
    action: Literal["facility", "override", "prepay", "writeoff"]
    target: UUID
    amount: Amount
    evidence: Name


class Review(Command):
    action: Literal["accept", "decline"]
    request: UUID


class Desk(CreditView):
    agreement: UUID
    name: str
    enabled: bool
    version: int
    ceiling: Decimal
    quotes: list[PartnerRequest]
    decisions: list[PartnerRequest]
    totals: dict[str, Decimal]


def workspace(db: Session, actor: UUID, outlet: str) -> list[Desk]:
    from .trade import credit

    check(reconciliation.permissions(db, actor, outlet) != "manager", 403)
    lock(db, "partners:" + outlet)
    accounts = []
    for a in db.scalars(
        select(Agreement)
        .filter_by(outlet=outlet, kind="trade")
        .order_by(Agreement.owner)
    ):
        view = credit(db, a)
        rows = repo.proposals(db, outlet, a.owner)
        buckets = {
            label: Decimal() for label in ("current", "1–30", "31–60", "61–90", "90+")
        }
        for invoice in view.aging:
            buckets[invoice.bucket] += invoice.outstanding
        accounts.append(
            Desk(
                **view.model_dump(),
                agreement=a.id,
                name=a.terms["name"],
                enabled=repo.enabled(db, a),
                version=a.version,
                ceiling=Decimal(a.terms["credit"]),
                totals=buckets,
                quotes=[
                    PartnerRequest.model_validate(r)
                    for r in rows
                    if r.kind == "quote"
                    and r.state == "posted"
                    and r.due
                    and r.due >= today()
                    and not any(
                        t.kind == "commit"
                        and t.parent == r.id
                        and t.state != "rejected"
                        for t in rows
                    )
                ],
                decisions=[
                    PartnerRequest.model_validate(r)
                    for r in rows
                    if r.kind.startswith("credit_")
                ],
            )
        )
    return accounts


def verify(db: Session, a: Agreement, row: Proposal, config: policy.Revision) -> None:
    from .trade import credit

    rules = config.proposal.rules
    check(row.amount > 0 or row.kind == "credit_facility", 422)
    check(
        row.snapshot["policy"] == config.version
        and row.snapshot["agreement"] == str(a.id)
    )
    check(a.owner not in (row.maker, row.reviewer), 403)
    rows = repo.proposals(db, a.outlet, a.owner)
    if row.kind == "credit_writeoff":
        check(rules.writeoffs)
        assert row.parent
        invoice = repo.request(db, a.outlet, row.parent)
        check(
            invoice.kind == "invoice"
            and invoice.owner == a.owner
            and not invoice.snapshot.get("prepaid")
            and invoice.state == "posted"
            and invoice.due
            and invoice.due < today()
        )
        reserved = sum(
            x.amount
            for x in rows
            if x.parent == invoice.id
            and x.id != row.id
            and x.state != "rejected"
            and x.kind in ("payment", "credit_writeoff")
        )
        check(row.amount + reserved <= invoice.amount)
        return
    check(repo.enabled(db, a) and row.snapshot["revision"] == a.version)
    if row.kind == "credit_facility":
        check(
            (rules.enabled or not row.amount)
            and row.amount <= min(Decimal(a.terms["credit"]), Decimal(rules.ceiling))
        )
        check(row.snapshot["previous"] == str(facility(rows, a)))
        return
    assert row.parent
    quote = repo.request(db, a.outlet, row.parent)
    check(
        quote.owner == a.owner
        and quote.kind == "quote"
        and quote.state == "posted"
        and quote.due
        and quote.due >= today()
        and quote.snapshot["revision"] == a.version
        and row.amount == quote.amount
    )
    check(
        not any(
            x.parent == quote.id and x.kind == "commit" and x.state != "rejected"
            for x in rows
        )
    )
    check(
        not any(
            x.kind in ("credit_prepay", "credit_override")
            and x.parent == quote.id
            and x.id != row.id
            and x.state != "rejected"
            and (
                x.kind == "credit_prepay"
                or x.state == "pending"
                or (x.posted or x.created) + timedelta(hours=rules.hours) > now()
            )
            and x.snapshot["policy"] == config.version
            for x in rows
        )
    )
    if row.kind == "credit_override":
        check(rules.enabled and rules.overrides and credit(db, a).limit > 0)
    else:
        check(row.kind == "credit_prepay")


def facility(rows: list[Proposal], a: Agreement) -> UUID | None:
    grants = [
        r
        for r in rows
        if r.kind == "credit_facility"
        and r.state == "posted"
        and r.snapshot["revision"] == a.version
    ]
    return max(grants, key=lambda r: r.posted or r.created).id if grants else None


def review(
    db: Session, actor: UUID, outlet: str, data: Request | Review
) -> PartnerRequest:
    role = reconciliation.permissions(db, actor, outlet)
    lock(db, "outlet:" + outlet)
    lock(db, "partners:" + outlet)
    payload = data.model_dump(mode="json")
    previous = db.get(Operation, (actor, data.key))
    if previous:
        check(previous.outlet == outlet and previous.payload == payload)
        return PartnerRequest.model_validate(previous.result)
    config = policy.active(db, outlet)
    check(config)
    assert config
    if isinstance(data, Request):
        check(role in ("finance", "both"), 403)
        parent = None
        if data.action == "facility":
            a = db.get(Agreement, data.target)
            if not a or a.outlet != outlet or a.kind != "trade":
                raise HTTPException(404)
        else:
            parent = repo.request(db, outlet, data.target)
            a = repo.contract(db, outlet, parent.owner, "trade")
            if not a:
                raise HTTPException(404)
        check(actor != a.owner, 403)
        evidence = data.evidence.strip().upper()
        check(len(evidence) >= 3, 422)
        check(
            not db.scalar(
                select(Proposal.id).where(
                    Proposal.outlet == outlet,
                    Proposal.kind.like("credit_%"),
                    Proposal.snapshot["evidence"].astext == evidence,
                    Proposal.state != "rejected",
                )
            )
        )
        rows = repo.proposals(db, outlet, a.owner)
        row = repo.draft(
            db,
            outlet,
            actor,
            a.owner,
            "credit_" + data.action,
            {
                "agreement": str(a.id),
                "revision": a.version,
                "previous": str(facility(rows, a)),
                "policy": config.version,
                "evidence": evidence,
                "reason": data.reason,
            },
            data.amount,
            parent.id if parent else None,
        )
        verify(db, a, row, config)
    else:
        check(role == "owner", 403)
        row = repo.request(db, outlet, data.request)
        check(row.kind.startswith("credit_") and row.state == "pending")
        check(actor not in (row.owner, row.maker), 403)
        row.reviewer = actor
        if data.action == "accept":
            check(
                reconciliation.permissions(db, row.maker, outlet)
                in ("finance", "both"),
                403,
            )
            account = repo.contract(db, outlet, row.owner, "trade")
            check(account)
            assert account
            verify(db, account, row, config)
            row.state = "posted"
            row.posted = now()
        else:
            row.state = "rejected"
    db.flush()
    record(db, actor, "d14." + data.action, row.id, outlet, data.reason)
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
    return result
