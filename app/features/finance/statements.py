"""Posted-only ledger, reconciliation and immutable close snapshots."""

from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, lock, now
from app.features.payments.models import Payment
from app.features.pos.models import Shift
from app.features.records.models import Revision, WorkItem
from app.features.records.operations import (
    ASSETS,
    EXPENSES,
    FINANCIAL,
    INCOME,
    LIABILITIES,
)

from .models import Case, FinanceEvent, Invoice, Journal, TillEntry
from .schemas import (
    AccountRow,
    BankMatch,
    FinanceCommand,
    FinanceResult,
    LedgerRow,
    ProposalInput,
    Statements,
)
from .service import discrepancy, invoice


def secure(db: Session, actor: UUID, outlet: str) -> None:
    require(db, actor, outlet, *REVIEWERS, area="finance")
    lock(db, "records:" + outlet)
    lock(db, "outlet:" + outlet)


def report(db: Session, outlet: str) -> Statements:
    events = list(
        db.scalars(
            select(FinanceEvent).filter_by(outlet=outlet).order_by(FinanceEvent.at)
        )
    )
    rows = [
        LedgerRow(
            id=j.id,
            source=j.kind,
            debit=j.debit,
            credit=j.credit,
            amount=j.amount,
            posted=j.posted,
            reversal_of=j.reversal_of,
        )
        for j in db.scalars(select(Journal).filter_by(outlet=outlet))
    ]
    for t in db.scalars(
        select(TillEntry)
        .join(Shift, Shift.id == TillEntry.shift)
        .where(Shift.outlet == outlet)
    ):
        rows.append(
            LedgerRow(
                id=t.id,
                source="pos_" + t.kind,
                debit=t.debit,
                credit=t.credit,
                amount=t.amount,
                posted=t.posted,
                reversal_of=t.reversal_of,
            )
        )
    pending = 0
    # Allocation changes the parent version without moving its original posting.
    posted_at = (
        select(func.min(Revision.at))
        .where(
            Revision.target == WorkItem.id,
            Revision.snapshot["state"].astext == "posted",
        )
        .scalar_subquery()
    )
    for w, at in db.execute(
        select(WorkItem, posted_at).where(
            WorkItem.outlet == outlet, WorkItem.kind.in_(FINANCIAL)
        )
    ):
        if w.state == "posted":
            rows.append(
                LedgerRow(
                    id=w.id,
                    source=w.kind,
                    reversal_of=UUID(w.details["reversal_of"])
                    if w.kind in ("correction", "charge_offset")
                    else None,
                    debit=w.details["debit"],
                    credit=w.details["credit"],
                    amount=w.amount,
                    posted=at,
                )
            )
        elif w.state in ("pending", "approved"):
            pending += 1
    closed = None
    for event in events:
        d = event.details
        if event.action == "post" and d.get("type") == "close":
            closed = event.at
        if "debit" in d:
            rows.append(
                LedgerRow(
                    id=event.id,
                    source=event.action,
                    debit=d["debit"],
                    credit=d["credit"],
                    amount=d["amount"],
                    posted=event.at,
                    reversal_of=d.get("reversal_of"),
                )
            )
    rows.sort(key=lambda x: (x.posted, x.id))
    groups = {
        "Assets": ASSETS,
        "Liabilities": LIABILITIES,
        "Capital": {"Equity"},
        "Income": INCOME,
        "Expenses": EXPENSES,
    }
    zero = Decimal("0.00")
    chart = {
        a: AccountRow(name=a, category=c, debit=zero, credit=zero, balance=zero)
        for c, names in groups.items()
        for a in sorted(names)
    }
    cash = {"cash", "drawer", "bank", "Bank", "Cash"}
    incoming = outgoing = zero
    for r in rows:
        chart[r.debit].debit += r.amount
        chart[r.credit].credit += r.amount
        if r.debit in cash and r.credit not in cash:
            incoming += r.amount
        if r.credit in cash and r.debit not in cash:
            outgoing += r.amount
    totals = dict.fromkeys(groups, zero)
    debit = credit = zero
    for a in chart.values():
        a.balance = a.debit - a.credit
        debit += max(a.balance, zero)
        credit += max(-a.balance, zero)
        totals[a.category] += (
            a.balance if a.category in ("Assets", "Expenses") else -a.balance
        )
    profit = totals["Income"] - totals["Expenses"]
    totals.update(
        Debit=debit,
        Credit=credit,
        Profit=profit,
        Equity=totals["Capital"] + profit,
        CashIn=incoming,
        CashOut=outgoing,
        CashFlow=incoming - outgoing,
    )
    invoices = {
        p: i
        for p, i in db.execute(
            select(Invoice.payment_id, Invoice.id)
            .join(Payment, Payment.id == Invoice.payment_id)
            .where(Payment.outlet == outlet)
        )
    }
    return Statements(
        chart=list(chart.values()),
        entries=rows,
        totals=totals,
        events=[FinanceResult.model_validate(e) for e in events],
        closed=closed,
        invoices=invoices,
        pending=pending,
    )


def proposal(db: Session, outlet: str, data: ProposalInput) -> dict[str, Any]:
    s = report(db, outlet)
    if data.action == "close":
        check(data.target is None and not s.pending and s.entries)
        check(not any(a.name == "cod_in_transit" and a.balance for a in s.chart))
        check(not s.closed or s.entries[-1].posted > s.closed)
        check(not db.scalar(select(Case.id).filter_by(outlet=outlet, resolved=None)))
        check(
            not db.scalar(
                select(Payment.id).where(
                    Payment.outlet == outlet,
                    Payment.method == "transfer",
                    Payment.state.in_(["paid", "refunded"]),
                    ~Payment.id.in_(
                        select(FinanceEvent.target).where(
                            FinanceEvent.outlet == outlet,
                            FinanceEvent.action == "match",
                            FinanceEvent.slot.is_not(None),
                        )
                    ),
                )
            )
        )
        return {
            "type": "close",
            "entries": [str(x.id) for x in s.entries],
            "totals": s.model_dump(mode="json")["totals"],
        }
    for item in s.entries:
        if (
            item.id == data.target
            and item.source == "journal"
            and s.closed
            and item.posted <= s.closed
        ):
            check(not any(x.reversal_of == item.id for x in s.entries))
            return {
                "type": "correct",
                "original": str(item.id),
                "amount": str(item.amount),
                "original_debit": item.debit,
                "original_credit": item.credit,
            }
    raise HTTPException(409)


def command(
    db: Session, actor: UUID, outlet: str, data: FinanceCommand
) -> FinanceResult:
    secure(db, actor, outlet)
    payload = data.model_dump(mode="json")
    old = db.scalar(select(FinanceEvent).filter_by(actor=actor, key=data.key))
    if old:
        check(old.command == payload and old.outlet == outlet)
        return FinanceResult.model_validate(old)
    e = FinanceEvent(
        id=uuid4(),
        actor=actor,
        key=data.key,
        action=data.action,
        target=data.target,
        outlet=outlet,
        command=payload,
        at=now(),
        slot=None,
    )
    if isinstance(data, BankMatch):
        p = db.scalar(
            select(Payment).filter_by(id=data.target, outlet=outlet, method="transfer")
        )
        if not p or p.state not in ("paid", "refunded"):
            raise HTTPException(404)
        check(actor != p.owner, 403)
        slot = "bank:" + str(p.id)
        check(
            not db.scalar(select(FinanceEvent.id).filter_by(outlet=outlet, slot=slot))
        )
        j = db.scalar(select(Journal).filter_by(payment_id=p.id, kind="capture"))
        inv = invoice(db, p.id)
        matched = bool(
            j
            and j.debit == "bank"
            and j.credit == "customer_deposits"
            and j.amount
            == p.amount
            == inv.snapshot.total
            == p.receipt_total
            == data.amount
            and p.reference == data.reference
        )
        e.details = {
            "matched": matched,
            "reference": data.reference,
            "amount": str(data.amount),
            "invoice": str(inv.id),
        }
        if matched:
            e.slot = slot
        else:
            discrepancy(db, outlet, actor, "bank_mismatch", e.id)
    elif isinstance(data, ProposalInput):
        require(db, actor, outlet, "manager", area="finance")
        e.details = proposal(db, outlet, data)
    else:
        request = db.scalar(
            select(FinanceEvent).filter_by(id=data.target, outlet=outlet)
        )
        if not request or request.action not in ("close", "correct"):
            raise HTTPException(404)
        prior = db.scalar(
            select(FinanceEvent).filter_by(
                outlet=outlet, slot="review:" + str(request.id)
            )
        )
        e.details = {"type": request.action}
        if data.action == "post":
            require(db, actor, outlet, "manager", area="finance")
            check(prior and prior.action == "approve")
            assert prior
            active_account(db, prior.actor)
            active_account(db, request.actor)
            require(db, prior.actor, outlet, *REVIEWERS, area="finance")
            require(db, request.actor, outlet, "manager", area="finance")
            check(
                request.details
                == dict(
                    proposal(db, outlet, ProposalInput.model_validate(request.command)),
                    reason=request.command["reason"],
                )
            )
            e.slot = "posted:" + str(request.id)
            d = request.details
            if request.action == "correct":
                e.details.update(
                    debit=d["original_credit"],
                    credit=d["original_debit"],
                    amount=d["amount"],
                    reversal_of=d["original"],
                )
            else:
                e.details = d.copy()
        else:
            check(actor != request.actor, 403)
            check(not prior)
            e.slot = "review:" + str(request.id)
    e.details["reason"] = data.reason
    db.add(e)
    record(db, actor, "finance." + data.action, e.id, outlet, data.reason)
    return FinanceResult.model_validate(e)
