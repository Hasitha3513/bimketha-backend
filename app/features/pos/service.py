from datetime import date
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.finance import service as finance
from app.features.governance import loyalty, refunds, tax
from app.features.governance import offline as policies
from app.features.governance.audit import record
from app.features.governance.boundaries import window
from app.features.governance.roles import DEFAULTS, LEGACY, current
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory import repository as lots
from app.features.inventory.commands import REVIEWERS, check, lock, now, today
from app.features.inventory.service import till_reverse
from app.features.partners import rewards

from . import exchanges, offline, sales, scope, wallet
from . import repository as repo
from .models import Action, DayClose, Receipt, Register, Review, Shift
from .schemas import (
    Basket,
    Bill,
    DailyTotals,
    Decide,
    Drawer,
    DrawerEvent,
    Estimate,
    Exchange,
    Lookup,
    OpenShift,
    RegisterView,
    Release,
    RenewOffline,
    RequestReversal,
    ReviewView,
    SaleView,
    Setup,
    ShiftView,
    TillCommand,
    TillLot,
    TillMemberView,
    TillResult,
    TillView,
)


def lookup(db: Session, actor: UUID, outlet: str, data: Lookup) -> TillMemberView:
    lock(db, "pos:" + outlet)
    require(db, actor, outlet, *sales.CASHIERS, area="pos")
    shift = repo.shift(db, outlet, data.shift)
    scope.check_shift(db, actor, shift)
    check(shift.cashier == actor and actor != data.member, 403)
    repo.active(db, shift)
    user = active_account(db, data.member)
    record(db, actor, "pos.lookup", user.id, outlet)
    return TillMemberView(
        name=user.name, available=rewards.balance(db, outlet, user.id, "redeem")
    )


def read(db: Session, actor: UUID, outlet: str) -> TillView:
    lock(db, "pos:" + outlet)
    grant = require(db, actor, outlet, "cashier", *REVIEWERS, area="pos")
    lock(db, "outlet:" + outlet)
    cashier = grant.role == "cashier"
    shifts = repo.shifts(db, outlet, actor=actor if cashier else None)
    w = window(current(db, actor, outlet))
    shifts = [s for s in shifts if scope.allowed(w, s)]
    ids = [s.id for s in shifts]
    admin = current(db, actor, outlet).role in ("business_owner", "super_admin")
    rules = refunds.rules(db, outlet)
    terms = loyalty.active(db, outlet)
    return TillView(
        tax=tax.terms(db, outlet),
        loyalty=loyalty.public(terms) if terms else None,
        exchanges=bool(rules and rules.exchanges),
        store_credit=bool(rules and rules.store_credit),
        offline_roles=sorted(set(DEFAULTS) | set(LEGACY)) if admin else [],
        offline_windows=[
            offline.status(db, s) for s in shifts if not s.closed and s.cashier == actor
        ],
        offline_policies=[
            policies.panel(db, outlet, code)
            for code in [
                "",
                *db.scalars(
                    select(Register.device)
                    .where(Register.outlet == outlet, Register.device != "")
                    .order_by(Register.device)
                ),
            ]
        ]
        if admin
        else [],
        lots=[
            TillLot(
                product=line.product,
                sku=batch.sku,
                code=batch.code,
                available=line.units - line.reserved,
                expiry=batch.expiry,
                size_g=batch.size_g,
            )
            for line, batch in lots.rows(db, outlet)
            if lots.usable(batch) and line.units > line.reserved
        ]
        if any(not s.closed and s.cashier == actor for s in shifts)
        else [],
        outlet=outlet,
        role=grant.role,
        day=today(),
        registers=[
            RegisterView.model_validate(x)
            for x in db.scalars(select(Register).where(Register.outlet == outlet))
            if not w.device or x.device in ("", w.device)
        ],
        shifts=[ShiftView.model_validate(s) for s in shifts],
        movements=[
            DrawerEvent(
                shift=a.target,
                action=a.kind,
                amount=Decimal(a.payload["amount"]),
                reason=a.payload["reason"],
                at=a.at,
            )
            for a in db.scalars(
                select(Action)
                .where(
                    Action.target.in_(ids),
                    Action.outlet == outlet,
                    Action.kind.in_(["cash_in", "cash_out"]),
                )
                .order_by(Action.at)
            )
        ],
        receipts=[
            SaleView.model_validate(r)
            for r in db.scalars(
                select(Receipt)
                .where(Receipt.shift.in_(ids))
                .order_by(Receipt.at.desc())
            )
        ],
        reviews=[
            ReviewView.model_validate(r)
            for r in db.scalars(
                select(Review)
                .where(Review.shift.in_(ids))
                .order_by(Review.created.desc())
            )
            if not cashier or r.actor == actor
        ],
        postings=finance.till_postings(db, ids),
        closes=[]
        if cashier or w.start or w.device
        else [
            DailyTotals.model_validate(c.report)
            for c in db.scalars(
                select(DayClose)
                .where(DayClose.outlet == outlet)
                .order_by(DayClose.day.desc())
            )
        ],
    )


def command(db: Session, actor: UUID, outlet: str, data: TillCommand) -> TillResult:
    roles = (
        REVIEWERS
        if isinstance(data, Decide)
        else ("manager",)
        if isinstance(
            data, (Setup, Estimate, policies.ProposeOffline, policies.ApproveOffline)
        )
        or data.action == "close_day"
        else sales.CASHIERS
    )
    # Take the POS lock before grant locks. Review posting checks two grants.
    lock(db, "pos:" + outlet)
    require(db, actor, outlet, *roles, area="pos", action=data.action)
    lock(db, "outlet:" + outlet)
    scope.verify(db, actor, outlet, data)
    payload = data.model_dump(mode="json")
    old = db.get(Action, (actor, data.key))
    if old:
        # Earlier receipts lack the optional D08 fields. Only normalize those defaults.
        previous = old.payload.copy()
        if isinstance(data, RequestReversal):
            previous.setdefault("sealed", False)
        if isinstance(data, Decide):
            previous.setdefault("reference", None)
            previous.setdefault("collected", "0")
        check(old.outlet == outlet and previous == payload)
        return TillResult.model_validate(old.result)
    result = apply(db, actor, outlet, data)
    db.add(
        Action(
            actor=actor,
            key=data.key,
            outlet=outlet,
            target=result.id,
            kind=data.action,
            payload=payload,
            result=result.model_dump(mode="json"),
            at=now(),
        )
    )
    record(db, actor, "pos." + data.action, result.id, outlet, data.reason)
    return result


def apply(db: Session, actor: UUID, outlet: str, data: TillCommand) -> TillResult:
    if isinstance(data, (policies.ProposeOffline, policies.ApproveOffline)):
        if data.device and not db.get(Register, (outlet, data.device)):
            raise HTTPException(404)
        revision = policies.change(db, actor, outlet, data)
        return TillResult(
            id=revision,
            state="proposed"
            if isinstance(data, policies.ProposeOffline)
            else "approved",
        )
    if isinstance(data, RenewOffline):
        shift = repo.shift(db, outlet, data.shift)
        check(shift.cashier == actor, 403)
        repo.active(db, shift)
        check(offline.status(db, shift).rules.enabled)
        return TillResult(id=shift.id, state="renewed")
    if isinstance(data, Basket):
        s = repo.shift(db, outlet, data.shift)
        check(s.cashier == actor, 403)
        repo.active(db, s)
        lines, total = sales.price(db, outlet, list(data.items))
        held = data.action == "hold"
        check(data.amount == 0 if held else 0 < data.amount < total)
        basket = Review(
            id=uuid4(),
            shift=s.id,
            device=s.device,
            actor=actor,
            outlet=outlet,
            kind=data.action,
            state="held" if held else "pending",
            reason=data.reason,
            payload=data.model_dump(mode="json"),
            estimate={"lines": lines, "total": str(total)},
            created=now(),
        )
        db.add(basket)
        return TillResult(
            id=basket.id, state=basket.state, review=ReviewView.model_validate(basket)
        )
    if isinstance(data, Release):
        saved = db.get(Review, data.review, with_for_update=True)
        if not saved or saved.outlet != outlet or saved.actor != actor:
            raise HTTPException(404)
        check(saved.state == "held" and saved.kind == "hold")
        if data.action == "resume":
            repo.active(db, repo.shift(db, outlet, saved.shift))
            original = Basket.model_validate(saved.payload)
            fresh, _ = sales.price(db, outlet, list(original.items))
            check(saved.estimate and fresh == saved.estimate["lines"])
        saved.state = "resumed" if data.action == "resume" else "discarded"
        return TillResult(
            id=saved.id, state=saved.state, review=ReviewView.model_validate(saved)
        )
    if isinstance(data, Setup):
        device = data.device or ""
        if device:
            check(db.get(Register, (outlet, "")))
        row = db.get(Register, (outlet, device))
        if not row:
            check(data.version == 0)
            row = Register(outlet=outlet, device=device, version=0, referrals=False)
            db.add(row)
        check(
            row.version == data.version
            and (
                row.active != data.active
                or row.name != data.name
                or (data.referrals is not None and data.referrals != row.referrals)
            )
        )
        if data.referrals is not None:
            check(not device, 422)
            row.referrals = data.referrals
        row.name = data.name
        row.active = data.active
        row.version += 1
        return TillResult(
            id=data.key, state="configured", setting=RegisterView.model_validate(row)
        )
    if isinstance(data, OpenShift):
        repo.enabled(db, outlet, data.device)
        check(not db.get(DayClose, (outlet, today())))
        check(
            not db.scalar(
                select(Shift.id).where(
                    Shift.outlet == outlet,
                    Shift.device == data.device,
                    Shift.closed.is_(None),
                )
            )
        )
        s = Shift(
            id=uuid4(),
            cashier=actor,
            device=data.device,
            outlet=outlet,
            day=today(),
            opening=data.opening,
            expected=data.opening,
            opened=now(),
            version=0,
        )
        db.add(s)
        return TillResult(id=s.id, state="open", shift=ShiftView.model_validate(s))
    if isinstance(data, Drawer):
        s = repo.shift(db, outlet, data.shift)
        check(s.cashier == actor, 403)
        check(not s.closed and s.version == data.version)
        if data.action == "close":
            check(not repo.pending(db, [s.id]))
            s.counted = data.amount
            s.closed = now()
            if s.expected != s.counted:
                finance.discrepancy(db, outlet, actor, "pos_variance", s.id)
        else:
            repo.active(db, s)
            check(data.amount > 0)
            s.expected += data.amount if data.action == "cash_in" else -data.amount
            check(s.expected >= 0)
        s.version += 1
        return TillResult(
            id=s.id,
            state="closed" if s.closed else "open",
            shift=ShiftView.model_validate(s),
        )
    if isinstance(data, Exchange):
        return exchanges.request(db, actor, outlet, data)
    if isinstance(data, (RequestReversal, Estimate)):
        receipt = repo.original(db, outlet, data.receipt)
        check(
            not db.scalar(
                select(Review.id).where(
                    Review.receipt == receipt.id,
                    Review.kind.in_(["reverse", "partial", "exchange"]),
                    Review.state.in_(["pending", "approved", "posted"]),
                )
            )
        )
        quote = None
        if isinstance(data, RequestReversal):
            refunds.check_case(
                db,
                outlet,
                "reverse",
                sold=receipt.at,
                restock=data.restock,
                sealed=data.sealed,
            )
            s = repo.shift(db, outlet, data.shift)
            check(s.cashier == actor, 403)
            repo.active(db, s)
        else:
            s = repo.shift(db, outlet, receipt.shift)
            quote = sales.estimate(db, receipt, data)
        r = Review(
            id=uuid4(),
            shift=s.id,
            device=s.device,
            actor=actor,
            outlet=outlet,
            kind=data.action,
            receipt=receipt.id,
            state="pending",
            reason=data.reason,
            payload=data.model_dump(mode="json"),
            estimate=quote,
            created=now(),
        )
        db.add(r)
        return TillResult(id=r.id, state=r.state, review=ReviewView.model_validate(r))
    if isinstance(data, Decide):
        return decide(db, actor, outlet, data)
    return close_day(db, actor, outlet, data.day, data.key)


def decide(db: Session, actor: UUID, outlet: str, data: Decide) -> TillResult:
    r = db.get(Review, data.review, with_for_update=True)
    if not r or r.outlet != outlet:
        raise HTTPException(404)
    check(r.actor != actor, 403)
    if r.kind == "exchange":
        return exchanges.decide(db, actor, r, data)
    check(not data.collected, 422)
    if data.action == "reject":
        check(r.state in ("pending", "approved"))
        r.state = "rejected"
        r.reviewer = actor
    elif data.action == "approve":
        check(r.state == "pending" and r.kind != "replay")
        scope.limit(db, actor, r)
        if r.kind == "partial":
            assert r.receipt
            receipt = repo.original(db, outlet, r.receipt)
            check(
                sales.estimate(db, receipt, Estimate.model_validate(r.payload))
                == r.estimate
            )
            r.state = "accepted_estimate"
        else:
            check(not repo.shift(db, outlet, r.shift).closed)
            r.state = "approved"
        r.reviewer = actor
    else:
        check(r.state == "approved" and r.reviewer and r.kind in ("sync", "reverse"))
        assert r.reviewer
        scope.limit(db, r.reviewer, r)
        require(db, r.reviewer, outlet, *REVIEWERS, area="pos", action="approve")
        s = repo.shift(db, outlet, r.shift)
        repo.active(db, s)
        if r.kind == "sync":
            require(db, r.actor, outlet, *sales.CASHIERS, area="pos")
            r.receipt = sales.issue(db, s, Bill.model_validate(r.payload), True).id
        else:
            assert r.receipt and r.kind == "reverse"
            require(db, r.actor, outlet, *sales.CASHIERS, area="pos", action="reverse")
            receipt = repo.original(db, outlet, r.receipt)
            refunds.proof(db, actor, outlet, r.id, data.reference)
            check(s.expected >= receipt.cash)
            till_reverse(db, actor, outlet, receipt.id, r.payload["restock"])
            if receipt.method == "store_credit":
                wallet.entry(
                    db,
                    outlet,
                    wallet.member(receipt),
                    "restore",
                    receipt.id,
                    receipt.electronic,
                )
            finance.till_refund(db, s.id, receipt.id)
            if receipt.estimate is not None:
                r.estimate = {
                    "agent": str(receipt.agent),
                    "reversal": str(-receipt.estimate),
                }
            rewards.reverse(db, outlet, receipt.id)
            s.expected -= receipt.cash
            s.version += 1
        r.state = "posted"
    return TillResult(id=r.id, state=r.state, review=ReviewView.model_validate(r))


def close_day(
    db: Session, actor: UUID, outlet: str, day: date, key: UUID
) -> TillResult:
    check(day <= today() and not db.get(DayClose, (outlet, day)))
    shifts = repo.shifts(db, outlet, day)
    check(shifts and all(s.closed for s in shifts))
    w = window(current(db, actor, outlet))
    shifts = [s for s in shifts if scope.allowed(w, s)]
    ids = [s.id for s in shifts]
    check(not repo.pending(db, ids))
    postings = finance.till_postings(db, ids)
    gross = refunds = cash = electronic = credit = Decimal(0)
    for p in postings:
        if p.kind == "sale":
            gross += p.amount
        else:
            refunds += p.amount
        net = p.amount if p.kind == "sale" else -p.amount
        if p.tender == "cash":
            cash += net
        elif p.tender == "store_credit":
            credit += net
        elif p.tender == "electronic":
            electronic += net
    counted = sum((s.counted or Decimal(0) for s in shifts), Decimal(0))
    expected = sum((s.expected for s in shifts), Decimal(0))
    report = DailyTotals(
        day=day,
        sales=gross,
        refunds=refunds,
        net_cash=cash,
        electronic=electronic,
        store_credit=credit,
        counted=counted,
        expected=expected,
        variance=counted - expected,
    )
    db.add(
        DayClose(
            outlet=outlet,
            day=day,
            actor=actor,
            at=now(),
            report=report.model_dump(mode="json"),
        )
    )
    return TillResult(id=key, state="closed", report=report)


def cod_drawer(
    db: Session,
    outlet: str,
    actor: UUID,
    shift: UUID,
    order: UUID,
    amount: Decimal,
    refund: bool,
) -> None:
    """Called inside the delivery transaction under the POS advisory lock."""
    require(db, actor, outlet, "manager", "cashier", area="pos")
    lock(db, "outlet:" + outlet)
    till = repo.shift(db, outlet, shift)
    scope.check_shift(db, actor, till)
    check(till.cashier == actor, 403)
    repo.active(db, till)
    check(till.day == today())
    till.expected += -amount if refund else amount
    check(till.expected >= 0)
    till.version += 1
    db.add(
        Action(
            actor=actor,
            key=uuid4(),
            outlet=outlet,
            target=shift,
            kind="cash_out" if refund else "cash_in",
            payload={"amount": str(amount), "reason": "COD " + str(order)},
            result={"version": till.version},
            at=now(),
        )
    )
