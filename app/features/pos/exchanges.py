"""An exchange is quoted, independently reserved, then posted on the cashier's shift."""

from collections import Counter
from datetime import datetime, timedelta
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.finance import service as finance
from app.features.governance import refunds, royalty
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory import service as stock
from app.features.inventory.commands import REVIEWERS, check, now
from app.features.partners import rewards

from . import repository as repo
from . import sales, scope, wallet
from .models import Receipt, Review
from .schemas import Decide, Exchange, ReviewView, TillResult

CENT = Decimal(".01")


def validate(db: Session, r: Receipt, data: Exchange, delta: Decimal) -> None:
    same = {(i.slug, i.sku) for i in data.returns} == {
        (i.slug, i.sku) for i in data.replacements
    }
    policy = refunds.check_case(
        db,
        r.outlet,
        ("same" if same else "different") if data.replacements else "partial",
        sold=r.at,
        restock=data.restock,
        sealed=data.sealed,
    )
    check(policy and policy.exchanges)
    assert policy
    if data.replacements and policy.difference is not None:
        check(abs(delta) <= policy.difference)
    if data.credit:
        check(delta < 0 and policy.store_credit)
        active_account(db, wallet.member(r))


def quote(db: Session, r: Receipt, data: Exchange) -> dict[str, Any]:
    prior = Decimal(0)
    prior_tax = tax_credit = Decimal()
    previous = Decimal(0)
    used: Counter[tuple[str, str]] = Counter()
    for row in db.scalars(
        select(Review).filter_by(receipt=r.id, kind="exchange", state="posted")
    ):
        assert row.estimate
        prior += Decimal(row.estimate["original"])
        prior_tax += Decimal(row.estimate.get("tax_credit", "0"))
        previous += Decimal(row.estimate["surplus"])
        for i in row.payload["returns"]:
            used[i["slug"], i["sku"]] += i["units"]
    requested = {(i.slug, i.sku): i.units for i in data.returns}
    check(len(requested) == len(data.returns), 422)
    gross = sum((Decimal(i["subtotal"]) for i in r.lines), Decimal())
    offset = Decimal(0)
    net = Decimal(0)
    lots = []
    for line in r.lines:
        code = (line["slug"], line["sku"])
        skip = used[code]
        take = requested.pop(code, 0)
        check(skip + take <= line["units"])
        start = offset + skip * Decimal(line["price"])
        end = start + take * Decimal(line["price"])
        if "breakdown" in line:
            part = line["breakdown"]
            tax = Decimal(part["tax"])
            rounding = (
                "ROUND_HALF_UP" if part["rounding"] == "half_up" else "ROUND_HALF_EVEN"
            )
            tax_credit += (tax * (skip + take) / line["units"]).quantize(
                CENT, rounding
            ) - (tax * skip / line["units"]).quantize(CENT, rounding)
            due = Decimal(part["due"])
            net += (due * (skip + take) / line["units"]).quantize(CENT) - (
                due * skip / line["units"]
            ).quantize(CENT)
        else:
            net += (end * r.total / gross).quantize(CENT) - (
                start * r.total / gross
            ).quantize(CENT)
        offset += Decimal(line["subtotal"])
        for lot in line["lots"]:
            available = max(lot["units"] - skip, 0)
            skip = max(skip - lot["units"], 0)
            n = min(take, available)
            if n:
                lots.append({"batch": lot["batch"], "units": n})
                take -= n
        check(not take)
    check(not requested and 0 < net <= r.total - prior)
    lines, total = sales.price(db, r.outlet, data.replacements, replacement=True)
    delta = total - net
    validate(db, r, data, delta)
    surplus = max(-delta, Decimal(0))
    cash = ((previous + surplus) * r.cash / r.total).quantize(CENT) - (
        previous * r.cash / r.total
    ).quantize(CENT)
    electronic = surplus - cash
    credit = Decimal(0)
    if data.credit:
        cash = electronic = Decimal(0)
        credit = surplus
    elif r.method == "store_credit":
        credit = electronic
        electronic = Decimal(0)
    return {
        **(
            {"tax_credit": str(tax_credit), "prior_tax": str(prior_tax)}
            if "breakdown" in r.lines[0]
            else {}
        ),
        "prior": str(prior),
        "original": str(net),
        "replacement": str(total),
        "difference": str(delta),
        "surplus": str(surplus),
        "refund_cash": str(cash),
        "refund_electronic": str(electronic),
        "credit": str(credit),
        "collect": str(max(delta, Decimal(0))),
        "lines": lines,
        "lots": lots,
    }


def request(db: Session, actor: UUID, outlet: str, data: Exchange) -> TillResult:
    r = repo.original(db, outlet, data.receipt)
    s = repo.shift(db, outlet, data.shift)
    repo.active(db, s)
    check(s.cashier == actor and str(actor) != r.payload.get("member"), 403)
    check(
        not db.scalar(
            select(Review.id).where(
                Review.receipt == r.id,
                Review.kind.in_(["exchange", "partial", "reverse"]),
                Review.state.in_(["pending", "approved"])
                | ((Review.kind == "reverse") & (Review.state == "posted")),
            )
        )
    )
    row = Review(
        id=uuid4(),
        actor=actor,
        outlet=outlet,
        device=s.device,
        shift=s.id,
        kind="exchange",
        receipt=r.id,
        reason=data.reason,
        state="pending",
        created=now(),
        payload=data.model_dump(mode="json"),
        estimate=quote(db, r, data),
    )
    db.add(row)
    return TillResult(id=row.id, state=row.state, review=ReviewView.model_validate(row))


def decide(db: Session, actor: UUID, row: Review, cmd: Decide) -> TillResult:
    outlet = row.outlet
    data = Exchange.model_validate(row.payload)
    r = repo.original(db, outlet, data.receipt)
    q = row.estimate
    assert q
    if cmd.action == "reject":
        check(row.state in ("pending", "approved"))
        if row.state == "approved":
            stock.exchange_hold(db, actor, outlet, row.id, issue=False)
        row.state = "rejected"
        row.reviewer = actor
        return TillResult(
            id=row.id, state=row.state, review=ReviewView.model_validate(row)
        )
    check(str(actor) != r.payload.get("member"), 403)
    s = repo.shift(db, outlet, row.shift)
    repo.active(db, s)
    require(db, row.actor, outlet, *sales.CASHIERS, area="pos", action="exchange")
    scope.verify(db, row.actor, outlet, data)
    scope.verify(db, actor, outlet, data)
    check(s.cashier == row.actor, 403)
    validate(db, r, data, Decimal(q["difference"]))
    if cmd.action == "approve":
        check(row.state == "pending" and q == quote(db, r, data))
        refunds.limit(db, actor, outlet, Decimal(q["original"]), Decimal(q["prior"]))
        expires = now() + timedelta(minutes=15)
        for line in data.replacements:
            stock.allocate(
                db,
                actor,
                outlet,
                line.slug,
                line.sku,
                line.units,
                row.id,
                expires,
                "exchange",
            )
        row.estimate = {**q, "expires": expires.isoformat()}
        row.reviewer = actor
        row.state = "approved"
    else:
        check(
            row.state == "approved"
            and row.reviewer
            and cmd.collected == Decimal(q["collect"])
        )
        assert row.reviewer
        check(now() < datetime.fromisoformat(q["expires"]))
        require(db, row.reviewer, outlet, *REVIEWERS, area="pos", action="approve")
        scope.verify(db, row.reviewer, outlet, data)
        net = Decimal(q["original"])
        prior = Decimal(q["prior"])
        refunds.limit(db, row.reviewer, outlet, net, prior)
        refunds.proof(db, actor, outlet, row.id, cmd.reference)
        credit = Decimal(q["credit"])
        cash = Decimal(q["refund_cash"])
        check(s.expected >= cash)
        if credit:
            owner = wallet.member(r)
            active_account(db, owner)
            if data.credit:
                consent = wallet.find(db, outlet, "consent", row.id)
                check(
                    consent and consent.owner == owner and consent.amount == credit, 403
                )
            wallet.entry(
                db, outlet, owner, "issue" if data.credit else "restore", row.id, credit
            )
        issued = stock.exchange_hold(db, actor, outlet, row.id, issue=True)
        check(
            sum(int(i["units"]) for i in issued)
            == sum(i.units for i in data.replacements)
        )
        for lot in q["lots"]:
            stock.exchange_return(
                db,
                actor,
                outlet,
                row.id,
                r.id,
                UUID(lot["batch"]),
                lot["units"],
                data.restock,
            )
        basis = r.total - sum(
            (Decimal(i["breakdown"]["tax"]) for i in r.lines if "breakdown" in i),
            Decimal(),
        )
        changes = (
            rewards.exchange(
                db,
                outlet,
                r.id,
                row.id,
                prior - Decimal(q.get("prior_tax", "0")),
                net - Decimal(q.get("tax_credit", "0")),
                basis,
            )
            if basis
            else {}
        )
        # The return reverses its original rate. Replacement stock earns at issue.
        if data.replacements and (r.agent or royalty.active(db, outlet)):
            replacement = Decimal(q["replacement"]) - sum(
                (
                    Decimal(i["breakdown"]["tax"])
                    for i in q["lines"]
                    if "breakdown" in i
                ),
                Decimal(),
            )
            if r.agent:
                from app.features.partners import bonuses

                bonuses.pos_sale(db, outlet, r.agent, row.id, replacement)
            if royalty.active(db, outlet):
                rewards.turnover(db, outlet, row.id, replacement)
        finance.exchange(
            db,
            s.id,
            r.id,
            row.id,
            min(net, Decimal(q["replacement"])),
            cmd.collected,
            cash,
            Decimal(q["refund_electronic"]),
            credit,
        )
        s.expected += cmd.collected - cash
        s.version += 1
        row.estimate = {
            **q,
            "issued": issued,
            "rewards": changes,
            "posted": now().isoformat(),
        }
        row.state = "posted"
    return TillResult(id=row.id, state=row.state, review=ReviewView.model_validate(row))
