from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.inventory.commands import REVIEWERS, check, lock, now
from app.features.orders.schemas import QuoteView

from .models import Case, Check, Invoice, Journal, TillEntry
from .repository import balance
from .schemas import (
    Books,
    CaseView,
    CashCount,
    CountView,
    InvoiceView,
    Posting,
    TillPosting,
)


def capture(db: Session, payment: UUID, order: UUID, method: str, q: QuoteView) -> None:
    at = now()
    db.add(
        Invoice(
            order_id=order,
            payment_id=payment,
            issued=at,
            snapshot=q.model_dump(mode="json"),
        )
    )
    account = {
        "cod": "cod_in_transit",
        "cash": "cash",
        "transfer": "bank",
        "sandbox": "sandbox_clearing",
    }[method]
    db.add(
        Journal(
            outlet=q.outlet,
            payment_id=payment,
            kind="capture",
            debit=account,
            credit="customer_deposits",
            amount=q.total,
            posted=at,
        )
    )


def reverse(
    db: Session,
    payment: UUID,
    partial: Decimal | None = None,
    reference: UUID | None = None,
) -> None:
    original = db.scalars(
        select(Journal).where(Journal.payment_id == payment, Journal.kind == "capture")
    ).one()
    balance = original.amount - sum(
        db.scalars(select(Journal.amount).filter_by(reversal_of=original.id)), Decimal()
    )
    value = partial if partial is not None else balance
    check(0 < value <= balance)
    db.add(
        Journal(
            outlet=original.outlet,
            payment_id=payment,
            kind="partial:" + str(reference) if reference else "refund",
            debit=original.credit,
            credit=original.debit,
            amount=value,
            posted=now(),
            reversal_of=original.id,
        )
    )


def invoice(db: Session, payment: UUID) -> InvoiceView:
    row = db.scalar(select(Invoice).where(Invoice.payment_id == payment))
    if not row:
        raise HTTPException(404)
    return InvoiceView.model_validate(row)


def discrepancy(
    db: Session, outlet: str, actor: UUID, kind: str, reference: UUID
) -> None:
    lock(db, "outlet:" + outlet)
    db.add(
        Case(outlet=outlet, actor=actor, kind=kind, reference=reference, created=now())
    )
    record(db, actor, "finance.discrepancy", reference, outlet, kind)


def books(db: Session, actor: UUID, outlet: str) -> Books:
    require(db, actor, outlet, *REVIEWERS, area="finance")
    lock(db, "outlet:" + outlet)
    return Books(
        cash=balance(db, outlet),
        journals=[
            Posting.model_validate(j)
            for j in db.scalars(
                select(Journal).where(Journal.outlet == outlet).order_by(Journal.posted)
            )
        ],
        counts=[
            CountView.model_validate(c)
            for c in db.scalars(
                select(Check).where(Check.outlet == outlet).order_by(Check.created)
            )
        ],
        cases=[
            CaseView.model_validate(d)
            for d in db.scalars(
                select(Case).where(Case.outlet == outlet).order_by(Case.created)
            )
        ],
    )


def count(db: Session, actor: UUID, outlet: str, data: CashCount) -> CountView:
    require(db, actor, outlet, "manager", "cashier", area="finance")
    lock(db, "outlet:" + outlet)
    old = db.scalar(select(Check).where(Check.actor == actor, Check.key == data.key))
    if old:
        check(old.outlet == outlet and old.counted == data.counted)
        return CountView.model_validate(old)
    row = Check(
        id=uuid4(),
        outlet=outlet,
        actor=actor,
        expected=balance(db, outlet),
        created=now(),
        **data.model_dump(),
    )
    db.add(row)
    record(db, actor, "finance.count", row.id, outlet)
    if row.expected != row.counted:
        discrepancy(db, outlet, actor, "cash", row.id)
    return CountView.model_validate(row)


def resolve(db: Session, actor: UUID, outlet: str, id: UUID, note: str) -> CaseView:
    require(db, actor, outlet, *REVIEWERS, area="finance")
    row = db.get(Case, id, with_for_update=True)
    if not row or row.outlet != outlet:
        raise HTTPException(404)
    check(row.actor != actor, 403)
    if row.resolved:
        check(row.reviewer == actor and row.note == note)
    else:
        row.resolved = now()
        row.reviewer = actor
        row.note = note
        record(db, actor, "finance.resolve", id, outlet, note)
    return CaseView.model_validate(row)


def till_sale(
    db: Session,
    shift: UUID,
    receipt: UUID,
    cash: Decimal,
    electronic: Decimal,
    *,
    credit: bool = False,
) -> None:
    for tender, amount in (
        ("cash", cash),
        ("store_credit" if credit else "electronic", electronic),
    ):
        if amount:
            db.add(
                TillEntry(
                    receipt=receipt,
                    shift=shift,
                    kind="sale",
                    tender=tender,
                    debit="drawer"
                    if tender == "cash"
                    else "credit_liability"
                    if credit
                    else "sandbox_clearing",
                    credit="pos_sales",
                    amount=amount,
                    posted=now(),
                )
            )


def till_refund(db: Session, shift: UUID, receipt: UUID) -> None:
    originals = list(
        db.scalars(
            select(TillEntry).where(
                TillEntry.receipt == receipt, TillEntry.kind == "sale"
            )
        )
    )
    check(originals)
    for entry in originals:
        db.add(
            TillEntry(
                receipt=receipt,
                shift=shift,
                kind="refund",
                tender=entry.tender,
                debit=entry.credit,
                credit=entry.debit,
                amount=entry.amount,
                posted=now(),
                reversal_of=entry.id,
            )
        )


def till_postings(db: Session, shifts: list[UUID]) -> list[TillPosting]:
    return [
        TillPosting.model_validate(row)
        for row in db.scalars(
            select(TillEntry)
            .where(TillEntry.shift.in_(shifts))
            .order_by(TillEntry.posted)
        )
    ]


def recognize(
    db: Session,
    outlet: str,
    actor: UUID,
    order: UUID,
    amount: Decimal,
    returned: bool = False,
) -> None:
    from .models import FinanceEvent

    lock(db, "outlet:" + outlet)
    slot = "sale:" + str(order)
    entry = db.scalar(select(FinanceEvent).filter_by(outlet=outlet, slot=slot))
    if returned and not entry:
        return
    debit, credit = "customer_deposits", "Web sales"
    if returned:
        debit, credit = credit, debit
    db.add(
        FinanceEvent(
            id=uuid4(),
            key=uuid4(),
            outlet=outlet,
            actor=actor,
            slot="return:" + str(order) if returned else slot,
            action="return" if returned else "sale",
            target=order,
            command={},
            at=now(),
            details={
                "debit": debit,
                "credit": credit,
                "amount": str(amount),
                "reversal_of": str(entry.id) if entry else None,
            },
        )
    )


def transfer_cod(
    db: Session,
    outlet: str,
    actor: UUID,
    order: UUID,
    shift: UUID,
    amount: Decimal,
    refund: bool,
) -> None:
    from .models import FinanceEvent

    slot = "settle_cod:" + str(order)
    original = db.scalar(select(FinanceEvent).filter_by(outlet=outlet, slot=slot))
    check(bool(original) == refund)
    debit, credit = "drawer", "cod_in_transit"
    if refund:
        debit, credit = credit, debit
    db.add(
        FinanceEvent(
            id=uuid4(),
            key=uuid4(),
            actor=actor,
            outlet=outlet,
            action="refund_cod" if refund else "settle_cod",
            slot="refund_cod:" + str(order) if refund else slot,
            target=order,
            command={},
            at=now(),
            details={
                "amount": str(amount),
                "shift": str(shift),
                "debit": debit,
                "credit": credit,
                "reversal_of": str(original.id) if original else None,
            },
        )
    )


def exchange(
    db: Session,
    shift: UUID,
    receipt: UUID,
    case: UUID,
    offset: Decimal,
    collect: Decimal,
    cash: Decimal,
    electronic: Decimal,
    credit: Decimal,
) -> None:
    for kind, tender, account, value in [
        ("refund", "offset", "exchange_clearing", offset),
        ("sale", "offset", "exchange_clearing", offset),
        ("sale", "cash", "drawer", collect),
        ("refund", "cash", "drawer", cash),
        ("refund", "electronic", "sandbox_clearing", electronic),
        ("refund", "store_credit", "credit_liability", credit),
    ]:
        if value:
            db.add(
                TillEntry(
                    receipt=receipt,
                    shift=shift,
                    exchange=case,
                    kind=kind,
                    tender=tender,
                    debit=account if kind == "sale" else "pos_sales",
                    credit="pos_sales" if kind == "sale" else account,
                    amount=value,
                    posted=now(),
                )
            )
