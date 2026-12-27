from datetime import date
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import StrictBool
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.features.catalog.models import Category
from app.features.catalog.schemas import Slug
from app.features.catalog.service import listing
from app.features.engagement.repository import find
from app.features.identity.service import active_account
from app.features.inventory.commands import check, lock, today
from app.features.inventory.schemas import Code, Command, Money, Nonnegative
from app.features.orders.models import Order, Quote
from app.features.orders.schemas import Line

from .models import Access, Campaign, Redemption


class Launch(Command):
    action: Literal["campaign"]
    code: Code
    category: Slug
    product: Slug | None = None
    starts: date
    ends: date
    discount: Money
    minimum: Money
    consent: StrictBool = False


class Stop(Command):
    action: Literal["stop"]
    code: Code


class Rollout(Command):
    action: Literal["access"]
    member: UUID
    enabled: StrictBool
    version: Nonnegative


def administer(db: Session, outlet: str, data: Launch | Stop | Rollout) -> None:
    if isinstance(data, Rollout):
        active_account(db, data.member)
        access = db.get(Access, (outlet, data.member))
        if not access:
            access = Access(outlet=outlet, member=data.member, version=0, enabled=True)
            db.add(access)
        check(access.version == data.version and access.enabled != data.enabled)
        access.enabled = data.enabled
        access.version += 1
        return
    current = db.get(Campaign, (outlet, data.code))
    if isinstance(data, Stop):
        check(current and current.active)
        assert current
        current.active = False
        return
    cat = db.get(Category, (outlet, data.category))
    check(cat and cat.enabled and not current and data.starts <= data.ends, 409)
    if data.product:
        products = listing(db, outlet, "en", 1, slug=data.product).items
        check(products and products[0].category.slug == data.category)
    overlaps = select(Campaign).where(
        Campaign.outlet == outlet,
        Campaign.active,
        Campaign.category == data.category,
        Campaign.starts <= data.ends,
        Campaign.ends >= data.starts,
    )
    if data.product:
        overlaps = overlaps.where(
            or_(Campaign.product.is_(None), Campaign.product == data.product)
        )
    check(not db.scalar(overlaps))
    db.add(
        Campaign(
            outlet=outlet,
            active=True,
            **data.model_dump(exclude={"key", "action", "reason"}),
        )
    )


def price(
    db: Session,
    outlet: str,
    owner: UUID,
    code: str,
    lines: list[Line],
    categories: dict[str, str],
) -> Decimal:
    c = db.get(Campaign, (outlet, code))
    check(c and c.active and c.starts <= today() <= c.ends)
    assert c
    access = db.get(Access, (outlet, owner))
    check(not access or access.enabled, 403)
    if c.consent:
        lock(db, "engage:" + outlet)
        consent = find(db, outlet, "consent", str(owner))
        check(consent and consent.state == "enabled", 403)
    check(not db.get(Redemption, (outlet, code, owner)))
    eligible = [
        x
        for x in lines
        if categories[x.slug] == c.category and (not c.product or x.slug == c.product)
    ]
    gross = sum((x.original * x.units for x in eligible), Decimal(0))
    current = sum((x.subtotal for x in eligible), Decimal(0))
    check(gross >= c.minimum and 0 < gross - c.discount < current)
    return (current - gross + c.discount).quantize(Decimal("0.01"))


def redeem(db: Session, outlet: str, owner: UUID, code: str, order: UUID) -> None:
    db.add(Redemption(outlet=outlet, member=owner, code=code, order_id=order))


def report(db: Session, outlet: str) -> list[dict[str, str]]:
    rows = (
        select(Redemption, Order, Quote)
        .join(Order, Order.id == Redemption.order_id)
        .join(Quote, Quote.id == Order.quote_id)
        .where(Redemption.outlet == outlet)
    )
    return [
        {
            "code": r.code,
            "order": str(o.id),
            "state": o.state,
            "net": str(q.total) if o.state == "paid" else "0.00",
        }
        for r, o, q in db.execute(rows)
    ]
