from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import loyalty as policies
from app.features.governance.audit import record
from app.features.governance.models import Policy
from app.features.governance.service import require
from app.features.inventory.commands import REVIEWERS, check, lock, now
from app.features.orders.models import Order, Quote

from . import loyalty, network
from . import repository as repo
from .models import Agreement, Attribution, Entry
from .schemas import Storefront


def money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def store(db: Session, code: UUID) -> Storefront:
    a = db.get(Agreement, code)
    if not a or a.kind not in ("agent", "referrer") or not repo.enabled(db, a):
        raise HTTPException(404)
    publication = network.profile(db, a)
    check(
        publication.snapshot["visible"]
        if publication
        else not a.terms.get("application"),
        404,
    )
    return Storefront(
        code=a.id,
        outlet=a.outlet,
        name=publication.snapshot["name"] if publication else a.terms["name"],
        kind=a.kind,
    )


def matches(db: Session, order: UUID, code: UUID | None, assist: UUID | None) -> bool:
    row = db.get(Attribution, order)
    return (row.partner if row else None) == code and (
        row.assist if row else None
    ) == assist


def attribute(
    db: Session,
    outlet: str,
    buyer: UUID,
    order: UUID,
    total: Decimal,
    code: UUID | None,
    assist: UUID | None,
    q: Quote,
) -> None:
    check(not assist or code, 422)
    if not code:
        return
    lock(db, "partners:" + outlet)
    check(store(db, code).outlet == outlet, 404)
    a = db.get_one(Agreement, code)
    check(a.owner != buyer, 403)
    if assist:
        handoff = repo.request(db, outlet, assist)
        check(handoff.owner == buyer and handoff.maker == a.owner, 404)
        check(
            handoff.kind == "assist"
            and handoff.state == "posted"
            and handoff.snapshot["ref"] == str(a.id)
            and handoff.snapshot.get("revision", a.version) == a.version
        )
        check(
            len(q.lines) == 1
            and all(
                q.lines[0][k] == handoff.snapshot[k] for k in ("slug", "sku", "units")
            )
        )
        handoff.state = "used"
    if q.lines[0].get("breakdown"):
        total = sum((Decimal(i["breakdown"]["net"]) for i in q.lines), Decimal())
    referral = a.kind == "referrer"
    from app.features.governance import referral as policies

    from .referrals import award

    amount = Decimal(50) if referral else money(total * Decimal(a.terms["rate"]) / 100)
    config = policies.active(db, outlet)
    if config:
        rules = config.proposal.rules
        amount = award(rules, a, total) if rules.web else Decimal()
    db.add(
        Attribution(
            order_id=order,
            partner=a.id,
            assist=assist,
            version=a.version,
            kind="referral" if referral else "commission",
            amount=amount,
        )
    )
    record(db, buyer, "partner.attribute", order, outlet, str(code))


def append(
    db: Session,
    outlet: str,
    owner: UUID,
    source: UUID,
    kind: str,
    amount: Decimal,
    revision: int,
    reverse: UUID | None = None,
    *,
    policy_id: UUID | None = None,
    payout_id: UUID | None = None,
    bonus_id: UUID | None = None,
    royalty_id: UUID | None = None,
    origin: UUID | None = None,
) -> None:
    if amount:
        db.add(
            Entry(
                id=uuid4(),
                owner=owner,
                outlet=outlet,
                source=source,
                kind=kind,
                amount=amount,
                revision=revision,
                reversal_of=reverse,
                loyalty_policy=policy_id,
                payout_policy=payout_id,
                bonus_policy=bonus_id,
                royalty_policy=royalty_id,
                origin=origin,
                created=now(),
            )
        )


def earn(
    db: Session,
    outlet: str,
    buyer: UUID,
    order: UUID,
    total: Decimal,
    policy: policies.Revision | None,
    *,
    channel: str,
) -> None:
    lock(db, "partners:" + outlet)
    if not policy:
        append(db, outlet, buyer, order, "loyalty", total // 100, 1)
        return
    rules = policy.proposal.rules
    if channel == "web":
        if not rules.online:
            return
    elif not rules.pos or (channel == "sync" and not rules.offline):
        return
    points = (total // rules.spend) * rules.award
    append(
        db, outlet, buyer, order, "loyalty", points, policy.version, policy_id=policy.id
    )


def deliver(db: Session, outlet: str, buyer: UUID, order: UUID, total: Decimal) -> None:
    sale = db.get_one(Order, order)
    policy = (
        policies.render(db.get_one(Policy, sale.loyalty_policy))
        if sale.loyalty_policy
        else None
    )
    eligible = total
    quote = db.get_one(Quote, sale.quote_id)
    taxed = quote.lines[0].get("breakdown")
    if policy or taxed:
        from app.features.payments.credits import eligible_spend

        eligible = eligible_spend(db, sale, total)
    from app.features.governance import royalty

    if royalty.active(db, outlet):
        from app.features.payments.credits import eligible_spend

        turnover(db, outlet, order, eligible_spend(db, sale, total), web=True)
    earn(db, outlet, buyer, order, eligible, policy, channel="web")
    link = db.get(Attribution, order)
    if not link:
        return
    partner = db.get_one(Agreement, link.partner)
    if not repo.enabled(db, partner):
        return
    from app.features.payments.credits import eligible_spend

    from . import referrals

    managed = referrals.reserve(
        db, partner, buyer, order, eligible_spend(db, sale, total), "web"
    )
    if link.kind == "referral":
        prior = db.scalar(
            select(Entry.id)
            .join(Order, Order.id == Entry.source)
            .where(
                Entry.kind == "referral", Order.owner == buyer, Entry.outlet == outlet
            )
        )
        if prior:
            return
    amount = link.amount
    if link.kind == "commission":
        if taxed:
            basis = sum(
                (Decimal(i["breakdown"]["net"]) for i in quote.lines), Decimal()
            )
            amount = money(amount * eligible / basis) if basis else Decimal()
        else:
            amount = money(amount * total / quote.total)
    if link.kind == "commission":
        from app.features.payments.credits import eligible_spend

        from . import bonuses

        bonuses.accrue(
            db, outlet, partner, order, eligible_spend(db, sale, total), web=True
        )
    from app.features.governance import payout

    if managed:
        return
    config = payout.active(db, outlet) if link.kind == "commission" else None
    append(
        db,
        outlet,
        partner.owner,
        order,
        link.kind,
        amount,
        link.version,
        payout_id=config.id if config else None,
    )


def turnover(
    db: Session, outlet: str, receipt: UUID, total: Decimal, *, web: bool = False
) -> None:
    lock(db, "partners:" + outlet)
    a = db.scalar(
        select(Agreement).where(
            Agreement.outlet == outlet, Agreement.kind == "franchise", Agreement.active
        )
    )
    if a and repo.enabled(db, a):
        from app.features.governance import royalty

        config = royalty.active(db, outlet)
        if config:
            rules = config.proposal.rules
            included = (
                rules.enabled
                and (rules.web if web else rules.pos)
                and (rules.agreement, rules.agreement_version) == (a.id, a.version)
            )
            if included or not web:
                append(
                    db,
                    outlet,
                    a.owner,
                    receipt,
                    "turnover",
                    total,
                    a.version,
                    royalty_id=config.id if included else None,
                )
            return
        append(db, outlet, a.owner, receipt, "turnover", total, a.version)
        append(
            db,
            outlet,
            a.owner,
            receipt,
            "royalty_preview",
            -money(total * Decimal(a.terms["rate"]) / 100),
            a.version,
        )


def reverse(db: Session, outlet: str, source: UUID) -> None:
    lock(db, "partners:" + outlet)
    from .referrals import adjust

    adjust(db, source, Decimal(), Decimal(1), Decimal(1))
    rows = list(
        db.scalars(
            select(Entry).where(
                Entry.outlet == outlet,
                Entry.source == source,
                Entry.reversal_of.is_(None),
            )
        )
    )
    for row in rows:
        append(
            db,
            outlet,
            row.owner,
            source,
            row.kind + "_reversal",
            -row.amount,
            row.revision,
            row.id,
            policy_id=row.loyalty_policy,
            payout_id=row.payout_policy,
            bonus_id=row.bonus_policy,
            royalty_id=row.royalty_policy,
        )


def balance(
    db: Session, outlet: str, owner: UUID, kind: str, exclude: UUID | None = None
) -> Decimal:
    if kind == "withdraw":
        from app.features.governance import payout

        from . import payouts

        config = payout.active(db, outlet)
        if config:
            return payouts.balance(db, outlet, owner, config, exclude).available
    if kind == "redeem":
        gross = loyalty.statement(db, outlet, owner).balance
    else:
        gross = sum(
            (
                e.amount
                for e in repo.entries(db, outlet, owner)
                if e.kind.removesuffix("_reversal")
                in (
                    "commission",
                    "bonus",
                    "monthly_bonus",
                    "withdraw",
                    "agent_credit",
                    "agent_fee",
                )
            ),
            Decimal(0),
        )
    if kind == "withdraw":
        from app.features.governance import settlement

        from . import periods

        if settlement.active(db, outlet):
            gross = periods.cleared(db, outlet, owner, "agent")
    if kind == "withdraw":
        from . import bonuses

        gross -= bonuses.reserve(db, outlet, owner)
    held = sum(
        (
            r.amount
            for r in repo.proposals(db, outlet, owner)
            if r.id != exclude and r.kind == kind and r.state in ("pending", "approved")
        ),
        Decimal(0),
    )
    return gross - held


def pending(db: Session, outlet: str, owner: UUID) -> Decimal:
    a = repo.contract(db, outlet, owner, "agent")
    if not a or not repo.enabled(db, a):
        return Decimal(0)
    from app.features.delivery.models import Shipment

    rows = db.scalars(
        select(Attribution.amount)
        .join(Order, Order.id == Attribution.order_id)
        .join(Shipment, Shipment.order_id == Order.id)
        .where(
            Attribution.partner == a.id,
            Order.state == "paid",
            Shipment.stage.in_(
                ["queued", "picked", "packed", "ready", "dispatched", "failed"]
            ),
        )
    )
    from .models import ReferralClaim

    awaiting = db.scalars(
        select(ReferralClaim.amount)
        .filter_by(partner=a.id)
        .where(ReferralClaim.state.in_(["pending", "held"]))
    )
    return sum(rows, Decimal(0)) + sum(awaiting, Decimal())


def pos_estimate(
    db: Session,
    outlet: str,
    actor: UUID,
    buyer: UUID | None,
    code: UUID,
    total: Decimal,
    offline: bool = False,
) -> Decimal:
    """An estimate never creates a partner ledger entry."""
    from app.features.identity.service import active_account

    lock(db, "partners:" + outlet)
    a = db.get(Agreement, code)
    from app.features.governance import referral

    from .referrals import award

    config = referral.active(db, outlet)
    if (
        not a
        or a.outlet != outlet
        or a.kind not in (("agent", "referrer") if config else ("agent",))
        or not repo.enabled(db, a)
    ):
        raise HTTPException(409, "invalid_agent")
    if buyer:
        active_account(db, buyer)
    check(a.owner not in (buyer, actor), 403)
    if config:
        return (
            award(config.proposal.rules, a, total)
            if buyer
            and config.proposal.rules.pos
            and (not offline or config.proposal.rules.offline)
            else Decimal()
        )
    return money(total * Decimal(a.terms["rate"]) / 100)


def pos_points(
    db: Session,
    outlet: str,
    member: UUID,
    receipt: UUID,
    request_id: UUID,
    amount: Decimal,
    cashier: UUID,
    policy: policies.Revision | None,
) -> None:
    """Consume an independently approved member reservation exactly once."""
    row = repo.request(db, outlet, request_id)
    check(
        row.kind == "redeem"
        and row.owner == member
        and row.maker == member
        and row.state == "approved"
        and row.reviewer
        and row.reviewer != cashier
    )
    assert row.reviewer
    reviewer = row.reviewer
    require(db, reviewer, outlet, *REVIEWERS, area="partners")
    lock(db, "partners:" + outlet)
    db.refresh(row)
    check(row.state == "approved" and row.reviewer == reviewer)
    check(
        row.amount == amount
        and amount > 0
        and balance(db, outlet, member, "redeem", row.id) >= amount
    )
    active = loyalty.check_draw(db, outlet, member, amount)
    check(
        (active.version if active else 0)
        == (policy.version if policy else 0)
        == row.snapshot.get("loyalty_version", 0)
    )
    append(
        db,
        outlet,
        member,
        receipt,
        "redeem",
        -amount,
        policy.version if policy else 1,
        policy_id=policy.id if policy else None,
    )
    row.state = "posted"
    row.posted = now()
    record(db, cashier, "pos.redeem", receipt, outlet, str(row.id))


def exchange(
    db: Session,
    outlet: str,
    receipt: UUID,
    case: UUID,
    prior: Decimal,
    credit: Decimal,
    total: Decimal,
) -> dict[str, str]:
    """Post cumulative rounded deltas. The case links each adjustment to its receipt."""
    lock(db, "partners:" + outlet)
    from .referrals import adjust

    adjust(db, receipt, prior, credit, total)
    result = {}
    for row in db.scalars(
        select(Entry)
        .filter_by(outlet=outlet, source=receipt)
        .where(Entry.reversal_of.is_(None))
    ):
        delta = money(row.amount * prior / total) - money(
            row.amount * (prior + credit) / total
        )
        append(
            db,
            outlet,
            row.owner,
            case,
            row.kind + "_reversal",
            delta,
            row.revision,
            origin=row.id,
            policy_id=row.loyalty_policy,
            payout_id=row.payout_policy,
            bonus_id=row.bonus_policy,
            royalty_id=row.royalty_policy,
        )
        result[row.kind] = str(delta)
    return result
