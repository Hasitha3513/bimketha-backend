from collections import defaultdict
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.finance.models import FinanceEvent, Journal, TillEntry
from app.features.governance.boundaries import enforce
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory.commands import REVIEWERS, check, today
from app.features.pos.models import Shift

from . import costing, people, quotations
from . import repository as repo
from .models import WorkItem
from .schemas import (
    AddressQuote,
    Depreciate,
    Document,
    OffsetCharge,
    Payroll,
    QuoteDecision,
    Schedule,
    StaffDocument,
    StaffLink,
    Ticket,
    WorkCommand,
    WorkDecision,
    WorkView,
)

ASSETS = {
    "Cash",
    "Bank",
    "Bulk stock",
    "Finished goods",
    "Receivables",
    "Equipment",
    "Accumulated depreciation",
    "Recoverable tax",
    "cod_in_transit",
    "sandbox_clearing",
    "cash",
    "bank",
    "drawer",
}
LIABILITIES = {
    "Store credit",
    "Demo gift cards",
    "Supplier payable",
    "Commission payable",
    "Taxes due",
    "customer_deposits",
}
INCOME = {"Web sales", "Retail sales", "Wholesale sales", "pos_sales"}
EXPENSES = {
    "Operating expense",
    "Packaging loss",
    "Commissions",
    "Salaries",
    "Depreciation",
    "Cost of sales",
}
CHART = (ASSETS | LIABILITIES | INCOME | EXPENSES | {"Equity"}) - {
    x for x in ASSETS | LIABILITIES | INCOME if x.islower()
}
FINANCIAL = {
    "depreciation",
    "charge_offset",
    "correction",
    "journal",
    "allocation",
    "asset",
    "payroll",
    "invoice",
    "bill",
}


def trial(db: Session, outlet: str) -> dict[str, Decimal]:
    totals: dict[str, Decimal] = defaultdict(Decimal)
    entries = [
        (j.debit, j.credit, j.amount)
        for j in db.scalars(select(Journal).where(Journal.outlet == outlet))
    ]
    entries.extend(
        (t.debit, t.credit, t.amount)
        for t in db.scalars(
            select(TillEntry)
            .join(Shift, Shift.id == TillEntry.shift)
            .where(Shift.outlet == outlet)
        )
    )
    entries.extend(
        (e.details["debit"], e.details["credit"], Decimal(e.details["amount"]))
        for e in db.scalars(select(FinanceEvent).filter_by(outlet=outlet))
        if "debit" in e.details
    )
    pending = 0
    for w in repo.items(db, outlet):
        if w.kind in FINANCIAL:
            if w.state == "posted":
                entries.append((w.details["debit"], w.details["credit"], w.amount))
            elif w.state in ("pending", "approved"):
                pending += 1
    for debit, credit, amount in entries:
        totals[debit] += amount
        totals[credit] -= amount

    def total(accounts: set[str]) -> Decimal:
        return sum((totals[k] for k in accounts), Decimal())

    income = -total(INCOME)
    expenses = total(EXPENSES)
    return {
        "Debit total": sum((n for n in totals.values() if n > 0), Decimal()),
        "Credit total": -sum((n for n in totals.values() if n < 0), Decimal()),
        "Assets": total(ASSETS),
        "Liabilities": -total(LIABILITIES),
        "Equity": -totals["Equity"] + income - expenses,
        "Income": income,
        "Expenses": expenses,
        "Unposted journals": Decimal(pending),
    }


def create(
    db: Session,
    outlet: str,
    actor: UUID,
    kind: str,
    reference: str,
    details: dict[str, str],
    amount: Decimal = Decimal(),
    state: str = "pending",
    parent: UUID | None = None,
    origin: UUID | None = None,
    reviewer: UUID | None = None,
) -> WorkItem:
    check(0 <= amount < 10**16 and amount == amount.quantize(Decimal(".01")), 422)
    check(
        not db.scalar(
            select(WorkItem.id).where(
                WorkItem.outlet == outlet,
                WorkItem.kind == kind,
                WorkItem.reference == reference,
            )
        )
    )
    row = WorkItem(
        outlet=outlet,
        kind=kind,
        maker=actor,
        state=state,
        origin=origin,
        reviewer=reviewer,
        parent=parent,
        reference=reference,
        details=details,
        amount=amount,
        remaining=0,
    )
    db.add(row)
    db.flush()
    return row


def unlocked(rows: list[WorkItem], employee: UUID, month: str) -> None:
    check(
        not any(
            r.parent == employee
            and r.kind == "payroll"
            and r.details["month"] == month
            and r.state != "denied"
            for r in rows
        )
    )


def workforce(
    db: Session, outlet: str, actor: UUID, data: Schedule | Payroll
) -> WorkItem:
    employee = repo.item(db, outlet, data.employee)
    check(employee.kind == "employee" and employee.state == "active")
    rows = repo.items(db, outlet)
    ref = str(employee.id) + "/"
    if isinstance(data, Schedule):
        day = str(data.day)
        unlocked(rows, employee.id, day[:7])
        check(
            not any(
                r.parent == employee.id
                and r.details.get("day") == day
                and r.state != "denied"
                for r in rows
            )
        )
        return create(
            db,
            outlet,
            actor,
            data.action,
            ref + day,
            {"day": day},
            state="planned" if data.action == "shift" else "pending",
            parent=employee.id,
        )
    unlocked(rows, employee.id, data.month)
    month_rows = [
        r
        for r in rows
        if r.parent == employee.id and r.details.get("day", "").startswith(data.month)
    ]
    check(not any(r.state in ("planned", "pending") for r in month_rows))
    days = sum(r.state == "present" for r in month_rows)
    pay = employee.amount * days + data.extra - data.deductions
    check(days > 0 and pay > 0)
    return create(
        db,
        outlet,
        actor,
        "payroll",
        ref + data.month,
        {
            "month": data.month,
            "days": str(days),
            "extra": str(data.extra),
            "deductions": str(data.deductions),
            "debit": "Salaries",
            "credit": "Cash",
        },
        pay,
        parent=employee.id,
    )


def decide(db: Session, outlet: str, actor: UUID, data: WorkDecision) -> WorkItem:
    row = repo.item(db, outlet, data.item)
    check(row.version == data.version)
    a = data.action
    area = (
        "workforce"
        if row.kind in ("employee", "document", "shift", "leave", "payroll")
        else "records"
    )
    if row.kind in ("leave", "payroll", "shift"):
        assert row.parent
        employee = repo.item(db, outlet, row.parent)
        check(employee.state == "active")
        check(employee.details.get("account") != str(actor), 403)
    if row.kind == "bill" and a in ("approve", "post"):
        enforce(
            db,
            actor if a == "approve" or not row.reviewer else row.reviewer,
            outlet,
            "expense",
            row.amount,
        )
    if a in ("hire", "exit"):
        check(
            row.kind == "employee"
            and row.state == ("pending" if a == "hire" else "active")
        )
        if a == "exit":
            check(
                not any(
                    r.parent == row.id
                    and (
                        r.state in ("planned", "pending")
                        or (r.kind == "payroll" and r.state == "approved")
                    )
                    for r in repo.items(db, outlet)
                )
            )
        row.state = "active" if a == "hire" else "exited"
    elif a in ("present", "absent"):
        check(
            row.kind == "shift"
            and row.state == "planned"
            and row.details["day"] <= str(today())
        )
        row.state = a
    elif a in ("approve", "deny"):
        check(row.kind in FINANCIAL | {"leave"} and row.state == "pending")
        check(row.maker != actor, 403)
        require(db, row.maker, outlet, "manager", area=area, action=row.kind)
        row.reviewer = actor
        row.state = "approved" if a == "approve" else "denied"
        if a == "deny":
            row.reference += "/denied/" + str(row.id)
            if row.kind == "allocation":
                assert row.parent
                parent = repo.item(db, outlet, row.parent)
                parent.remaining += row.amount
                parent.version += 1
    else:
        check(row.kind in FINANCIAL and row.state == "approved" and row.reviewer)
        assert row.reviewer
        for user in (row.maker, row.reviewer):
            active_account(db, user)
        require(db, row.maker, outlet, "manager", area=area, action=row.kind)
        require(db, row.reviewer, outlet, *REVIEWERS, area=area)
        row.state = "posted"
        if row.kind in ("invoice", "bill"):
            row.remaining = row.amount
    row.version += 1
    return row


def command(
    db: Session, outlet: str, actor: UUID, data: WorkCommand | Ticket
) -> WorkView:
    cmd, old = repo.begin(db, actor, outlet, data.action, data)
    if not isinstance(data, Ticket):
        area = (
            "workforce"
            if isinstance(data, (Schedule, Payroll, StaffDocument, StaffLink))
            else "records"
        )
        if isinstance(data, WorkDecision) and repo.item(db, outlet, data.item).kind in (
            "employee",
            "document",
            "shift",
            "leave",
            "payroll",
        ):
            area = "workforce"
        require(
            db,
            actor,
            outlet,
            *(
                REVIEWERS
                if data.action in ("approve", "deny", "approve_quote", "reject_quote")
                else ("manager",)
            ),
            area=area,
            action=data.action,
        )
    if old:
        return WorkView.model_validate(old.snapshot)
    if isinstance(data, Ticket):
        row = create(
            db,
            outlet,
            actor,
            "ticket",
            str(uuid4()),
            {"subject": data.subject, "message": data.message},
            state="open",
        )
    elif isinstance(data, (AddressQuote, QuoteDecision)):
        row = quotations.change(db, outlet, actor, data)
    elif isinstance(data, (Depreciate, OffsetCharge)):
        row = costing.charge(db, outlet, actor, data)
    elif isinstance(data, StaffLink):
        row = people.bind(db, outlet, actor, data)
    elif isinstance(data, StaffDocument):
        employee = repo.item(db, outlet, data.employee)
        check(employee.kind == "employee" and employee.state == "active")
        row = create(
            db,
            outlet,
            actor,
            "document",
            str(data.evidence),
            {"category": data.category},
            state="posted",
            parent=employee.id,
        )
    elif isinstance(data, Document):
        debit, credit = (
            ("Receivables", "Wholesale sales")
            if data.action == "invoice"
            else ("Bulk stock", "Supplier payable")
        )
        row = create(
            db,
            outlet,
            actor,
            data.action,
            data.reference,
            {"party": data.party, "debit": debit, "credit": credit},
            data.amount,
        )
    elif isinstance(data, WorkDecision):
        row = decide(db, outlet, actor, data)
    else:
        row = workforce(db, outlet, actor, data)
    db.flush()
    view = WorkView.model_validate(row)
    repo.finish(db, actor, cmd, view)
    return view
