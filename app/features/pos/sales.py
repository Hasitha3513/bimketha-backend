from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.cart.schemas import Item
from app.features.catalog.service import listing
from app.features.finance import service as finance
from app.features.governance import loyalty, refunds, tax
from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.identity.service import active_account
from app.features.inventory import service as stock
from app.features.inventory.commands import REVIEWERS, check, lock, now
from app.features.partners import rewards

from . import repository as repo
from . import scope, wallet
from .models import Receipt, Review, Shift
from .offline import enforce
from .schemas import Bill, Estimate, SaleItem, SaleView, SyncResult

CASHIERS = ("cashier", "manager")


def price(
    db: Session, outlet: str, items: list[Item], *, replacement: bool = False
) -> tuple[list[dict[str, Any]], Decimal]:
    check(len({(i.slug, i.sku) for i in items}) == len(items))
    total = Decimal(0)
    lines = []
    categories = {}
    for item in sorted(items, key=lambda x: (x.slug, x.sku)):
        page = listing(db, outlet, "en", 1, slug=item.slug, for_checkout=True)
        if not page.items:
            raise HTTPException(409, "unavailable")
        product = page.items[0]
        categories[item.slug] = product.category.slug
        pack = next((p for p in product.packs if p.sku == item.sku), None)
        if not pack or pack.available < item.units:
            raise HTTPException(409, "stock")
        if isinstance(item, SaleItem) and (
            item.price != pack.price
            or (item.revision and item.revision != product.revision)
        ):
            raise HTTPException(409, "price")
        subtotal = pack.price * item.units
        total += subtotal
        lines.append(
            {
                "slug": item.slug,
                "sku": item.sku,
                "units": item.units,
                "price": str(pack.price),
                "name": product.name,
                "revision": str(product.revision),
                "subtotal": str(subtotal),
            }
        )
    rev = tax.active(db, outlet)
    if rev:
        for line in lines:
            line["category"] = categories[str(line["slug"])]
        if replacement:
            total = apply_tax(lines, rev, total)
    return lines, total.quantize(Decimal("0.01"))


def apply_tax(
    lines: list[dict[str, Any]], rev: tax.Revision, total: Decimal
) -> Decimal:
    gross = sum((Decimal(i["subtotal"]) for i in lines), Decimal())
    offset = allocated = due = Decimal()
    for line in lines:
        offset += Decimal(line["subtotal"])
        end = (offset * total / gross).quantize(Decimal(".01"))
        part = tax.calculate(rev, line["slug"], line["category"], end - allocated)
        line["breakdown"] = part.model_dump(mode="json")
        allocated = end
        due += part.due
    return due


def estimate(db: Session, r: Receipt, data: Estimate) -> dict[str, Any]:
    amounts = {(i["slug"], i["sku"]): i for i in r.lines}
    returned = Decimal(0)
    count = 0
    for item in data.returns:
        line = amounts.pop((item.slug, item.sku), None)
        if not line or item.units > line["units"]:
            raise HTTPException(409)
        returned += (
            (Decimal(line["breakdown"]["due"]) * item.units / line["units"]).quantize(
                Decimal(".01")
            )
            if "breakdown" in line
            else Decimal(line["price"]) * item.units
        )
        count += item.units
    check(count < sum(i["units"] for i in r.lines))
    lines, replacement = price(db, r.outlet, data.replacements, replacement=True)
    same = {(i.slug, i.sku) for i in data.returns} == {
        (i.slug, i.sku) for i in data.replacements
    }
    policy = refunds.check_case(
        db, r.outlet, "same" if same else "different", sold=r.at
    )
    split: dict[str, str] = {}
    if policy:
        gross = sum((Decimal(i["subtotal"]) for i in r.lines), Decimal())
        if "breakdown" not in r.lines[0]:
            returned = (returned * r.total / gross).quantize(Decimal(".01"))
        check(0 < returned <= r.total)
        if policy.difference is not None:
            check(abs(replacement - returned) <= policy.difference)
        surplus = max(Decimal(0), returned - replacement)
        cash = (surplus * r.cash / r.total).quantize(Decimal(".01"))
        split = {
            "refund_cash": str(cash),
            "refund_electronic": str(surplus - cash),
            "collect": str(max(Decimal(0), replacement - returned)),
        }
    return {
        **split,
        "original": str(returned),
        "replacement": str(replacement),
        "difference": str(replacement - returned),
        "lines": lines,
    }


def issue(db: Session, s: Shift, b: Bill, offline: bool) -> Receipt:
    store, device = repo.active(db, s)
    if (store.version, device.version) != (b.outlet_version, b.device_version):
        raise HTTPException(409, "policy_changed")
    stock.begin_checkout(db, s.cashier, s.outlet)
    lines, total = price(db, s.outlet, list(b.items))
    if offline:
        enforce(db, s, b, total)
    check(bool(b.discount) == bool(b.saving) and bool(b.redemption) == bool(b.points))
    check(not b.method or b.electronic > 0)
    approval = None
    if b.discount:
        approval = db.get(Review, b.discount, with_for_update=True)
        if (
            not approval
            or approval.shift != s.id
            or approval.kind != "discount"
            or approval.state != "approved"
            or not approval.reviewer
        ):
            raise HTTPException(409)
        require(
            db, approval.reviewer, s.outlet, *REVIEWERS, area="pos", action="approve"
        )
        scope.limit(db, approval.reviewer, approval)
        check(
            approval.estimate
            and approval.estimate["lines"] == lines
            and Decimal(approval.payload["amount"]) == b.saving
        )
    check(not b.redemption or b.member)
    if b.member:
        check(s.cashier != b.member and (not b.buyer or b.buyer == b.member), 403)
        active_account(db, b.member)
    policy = loyalty.active(db, s.outlet) if b.member else None
    discount = b.points
    if policy and b.points:
        terms = policy.proposal.rules
        discount = b.points * terms.value
        check(
            b.loyalty_version == policy.version
            and discount * 100 <= (total - b.saving) * terms.percent
        )
    total -= b.saving + discount
    rev = tax.active(db, s.outlet)
    check(b.tax_version == (rev.version if rev else None))
    if rev:
        check(total > 0 and not offline)
        total = apply_tax(lines, rev, total)
        check(total == b.tax_total)
    if total <= 0 or b.electronic > total or b.electronic + b.cash < total:
        raise HTTPException(409, "tender")
    cash = total - b.electronic
    check(not b.buyer or b.agent, 422)
    check(not b.buyer or not b.member or b.member == b.buyer, 422)
    check(not b.agent or store.referrals)
    check((b.method == "store_credit") == bool(b.credit_permit), 422)
    if b.credit_permit:
        check(not offline and b.member, 403)
        assert b.member
        wallet.spend(db, s.outlet, b.member, b.credit_permit, b.electronic)
    receipt_id = uuid4()
    if b.redemption and b.member:
        rewards.pos_points(
            db,
            s.outlet,
            b.member,
            receipt_id,
            b.redemption,
            b.points,
            s.cashier,
            policy,
        )
    eligible = total - sum(
        (Decimal(i["breakdown"]["tax"]) for i in lines if "breakdown" in i), Decimal()
    )
    row = Receipt(
        agent=b.agent,
        estimate=rewards.pos_estimate(
            db, s.outlet, s.cashier, b.member or b.buyer, b.agent, eligible, offline
        )
        if b.agent
        else None,
        id=receipt_id,
        outlet=s.outlet,
        shift=s.id,
        device=s.device,
        client_id=b.client_id,
        cashier=s.cashier,
        offline=offline,
        lines=lines,
        payload=b.model_dump(mode="json"),
        total=total,
        cash=cash,
        electronic=b.electronic,
        change=b.cash - cash,
        at=now(),
    )
    for line in lines:
        line["lots"] = stock.till_issue(
            db, s.cashier, s.outlet, row.id, line["slug"], line["sku"], line["units"]
        )
    s.expected += cash
    s.version += 1
    db.add(row)
    db.flush()
    if approval:
        approval.receipt = row.id
        approval.state = "posted"
    if b.member:
        rewards.earn(
            db,
            s.outlet,
            b.member,
            row.id,
            eligible,
            policy,
            channel="sync" if offline else "pos",
        )
    if b.credit_permit:
        finance.till_sale(db, s.id, row.id, cash, b.electronic, credit=True)
    else:
        finance.till_sale(db, s.id, row.id, cash, b.electronic)
    if b.agent:
        from app.features.partners import bonuses
        from app.features.partners.models import Agreement
        from app.features.partners.referrals import reserve

        reserve(
            db,
            db.get_one(Agreement, b.agent),
            b.member or b.buyer,
            row.id,
            eligible,
            "sync" if offline else "pos",
            s.cashier,
        )
        bonuses.pos_sale(db, s.outlet, b.agent, row.id, eligible)
    rewards.turnover(db, s.outlet, row.id, eligible)
    record(db, s.cashier, "pos.sync" if offline else "pos.sale", row.id, s.outlet)
    return row


def intake(db: Session, actor: UUID, outlet: str, b: Bill, offline: bool) -> SyncResult:
    check(not offline or (not b.credit_permit and b.method != "store_credit"), 403)
    lock(db, "pos:" + outlet)
    require(db, actor, outlet, *CASHIERS, area="pos")
    lock(db, "outlet:" + outlet)
    s = repo.shift(db, outlet, b.shift)
    scope.check_shift(db, actor, s)
    check(s.cashier == actor and s.device == b.device, 403)
    old = repo.prior(db, outlet, b.device, b.client_id)
    conflict = repo.conflict(db, outlet, b.device, b.client_id)
    existing = old or conflict
    if existing:
        scope.check_shift(db, actor, repo.shift(db, outlet, existing.shift))
        check(
            existing.actor == actor
            if isinstance(existing, Review)
            else existing.cashier == actor,
            403,
        )
        if Bill.model_validate(existing.payload) != b:
            if not offline:
                raise HTTPException(409)
            # A changed ticket must never replace or re-post the original.
            payload = b.model_dump(mode="json")
            duplicate = db.scalar(
                select(Review).where(
                    Review.actor == actor,
                    Review.shift == s.id,
                    Review.kind == "replay",
                    Review.payload == payload,
                )
            )
            if not duplicate:
                duplicate = Review(
                    id=uuid4(),
                    outlet=outlet,
                    device=s.device,
                    actor=actor,
                    shift=s.id,
                    kind="replay",
                    receipt=old.id if old else None,
                    state="pending",
                    payload=payload,
                    reason="changed_replay",
                    created=now(),
                )
                db.add(duplicate)
                record(
                    db, actor, "pos.conflict", duplicate.id, outlet, duplicate.reason
                )
            return SyncResult(
                client_id=b.client_id,
                status="rejected",
                reason=duplicate.reason,
                review=duplicate.id,
            )
        if old:
            return SyncResult(
                client_id=b.client_id,
                status="already_processed",
                sale=SaleView.model_validate(old),
            )
        assert conflict
        return SyncResult(
            client_id=b.client_id,
            status="rejected" if conflict.state == "rejected" else "review_required",
            review=conflict.id,
            reason=conflict.reason,
        )
    try:
        with db.begin_nested():
            sale = issue(db, s, b, offline)
    except HTTPException as exc:
        if not offline or exc.status_code not in (404, 409):
            raise
        review = Review(
            id=uuid4(),
            outlet=outlet,
            device=b.device,
            shift=s.id,
            client_id=b.client_id,
            actor=actor,
            kind="sync",
            state="pending",
            reason="shift_closed" if s.closed else str(exc.detail),
            payload=b.model_dump(mode="json"),
            created=now(),
        )
        db.add(review)
        record(db, actor, "pos.conflict", review.id, outlet, review.reason)
        return SyncResult(
            client_id=b.client_id,
            status="review_required",
            review=review.id,
            reason=review.reason,
        )
    return SyncResult(
        client_id=b.client_id, status="accepted", sale=SaleView.model_validate(sale)
    )
