from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.cart import service as cart
from app.features.catalog.service import listing
from app.features.customers.schemas import AddressView
from app.features.customers.service import owned
from app.features.delivery import planning
from app.features.governance import loyalty, tax
from app.features.governance.audit import record
from app.features.inventory import service as inventory
from app.features.partners import rewards
from app.features.promotions import service as promotions

from . import mail, options
from . import repository as repo
from .models import Event, Order, Quote
from .schemas import Cancel, Checkout, CustomerOrderView, Line, QuoteView, RequestQuote


def now() -> datetime:
    return datetime.now(UTC)


def validate(condition: object) -> None:
    if not condition:
        raise HTTPException(409)


def calculate(
    db: Session, owner: UUID, data: RequestQuote, lock: bool = False
) -> QuoteView:
    basket = cart.read(db, owner, data.outlet)
    validate(basket.version == data.version and basket.items)
    address = (
        AddressView.model_validate(owned(db, owner, data.address_id))
        if data.address_id
        else None
    )
    categories = {}
    lines = []
    availability = []
    expires = now() + timedelta(minutes=10)
    for item in sorted(basket.items, key=lambda x: (x.slug, x.sku)):
        page = listing(
            db, data.outlet, data.locale, 1, slug=item.slug, for_checkout=lock
        )
        validate(page.items)
        product = page.items[0]
        categories[item.slug] = product.category.slug
        pack = next((p for p in product.packs if p.sku == item.sku), None)
        if not pack or pack.available < item.units:
            raise HTTPException(409)
        availability.append(pack.available)
        for boundary in (product.ends, pack.changes_at):
            if boundary:
                expires = min(expires, boundary)
        lines.append(
            Line(
                product=product.id,
                revision=product.revision,
                slug=item.slug,
                sku=item.sku,
                name=product.name,
                size=pack.size,
                unit=pack.unit,
                units=item.units,
                original=pack.original,
                promotion=pack.promotion,
                price=pack.price,
                subtotal=pack.price * item.units,
            )
        )
    total = sum((line.subtotal for line in lines), Decimal(0)).quantize(Decimal("0.01"))
    saving = (
        promotions.price(db, data.outlet, owner, data.coupon, lines, categories)
        if data.coupon
        else None
    )
    frozen = options.freeze(db, owner, data, lines, availability, total - (saving or 0))
    revision = tax.active(db, data.outlet)
    if revision:
        for line in lines:
            amount = line.subtotal - (line.coupon_share or Decimal())
            line.breakdown = tax.calculate(
                revision, line.slug, categories[line.slug], amount
            )
            line.tax = line.breakdown.tax
            total += line.breakdown.due - amount
    return QuoteView(
        options=frozen,
        coupon=data.coupon,
        saving=saving,
        id=uuid4(),
        outlet=data.outlet,
        version=basket.version,
        locale=data.locale,
        address=address,
        lines=lines,
        total=total
        - (saving or 0)
        + (frozen.packaging + frozen.delivery_fee if frozen else 0),
        expires=expires,
    )


def quote(db: Session, owner: UUID, data: RequestQuote) -> QuoteView:
    previous = db.scalar(
        select(Quote).where(Quote.owner == owner, Quote.key == data.key)
    )
    if previous:
        view = QuoteView.model_validate(previous)
        validate(
            (
                view.coupon,
                view.outlet,
                view.version,
                view.locale,
                view.address.id if view.address else None,
            )
            == (data.coupon, data.outlet, data.version, data.locale, data.address_id)
        )
        validate((view.options.selected if view.options else None) == data.selected)
        return view
    view = calculate(db, owner, data)
    db.add(
        Quote(
            options=view.options.model_dump(mode="json") if view.options else None,
            coupon=view.coupon,
            saving=view.saving,
            id=view.id,
            owner=owner,
            key=data.key,
            outlet=view.outlet,
            version=view.version,
            locale=view.locale,
            address=view.address.model_dump(mode="json") if view.address else None,
            lines=[line.model_dump(mode="json") for line in view.lines],
            total=view.total,
            expires=view.expires,
        )
    )
    record(db, owner, "quote.created", view.id, view.outlet)
    return view


def render(row: Order, q: Quote) -> CustomerOrderView:
    elapsed = row.state == "pending" and row.expires <= now()
    return CustomerOrderView(
        id=row.id,
        quote=QuoteView.model_validate(q),
        state="expired" if elapsed else row.state,
        created=row.created,
        expires=row.expires,
        closed=row.expires if elapsed else row.closed,
        reason=row.reason,
    )


def emit(db: Session, row: Order, q: Quote) -> None:
    db.flush()
    event = Event(id=uuid4(), order_id=row.id, state=row.state, created=now())
    db.add(event)
    mail.enqueue(db, row.owner, q.outlet, event)
    record(db, row.owner, "order." + row.state, row.id, q.outlet, row.reason or "")


def checkout(db: Session, owner: UUID, data: Checkout) -> CustomerOrderView:
    previous = db.scalar(
        select(Order).where(Order.owner == owner, Order.key == data.key)
    )
    if previous:
        validate(previous.quote_id == data.quote_id)
    q = repo.quote(db, owner, data.quote_id)
    snapshot = QuoteView.model_validate(q)
    choices = snapshot.options.selected if snapshot.options else None
    if choices:
        for field in ("collection_site", "ref", "assist"):
            validate(getattr(data, field) in (None, getattr(choices, field)))
        data = data.model_copy(update=choices.model_dump(exclude={"gift"}))
    if previous:
        validate(
            planning.matches(db, previous.id, data.collection_site)
            and rewards.matches(db, previous.id, data.ref, data.assist)
        )
        return render(previous, q)
    validate(
        q.expires > now()
        and not db.scalar(select(Order.id).where(Order.quote_id == q.id))
    )
    inventory.begin_checkout(db, owner, q.outlet)
    fresh = calculate(
        db,
        owner,
        RequestQuote(
            selected=choices,
            coupon=q.coupon,
            key=q.key,
            outlet=q.outlet,
            version=q.version,
            locale=snapshot.locale,
            address_id=snapshot.address.id if snapshot.address else None,
        ),
        lock=True,
    )
    validate(
        snapshot.lines == fresh.lines
        and snapshot.address == fresh.address
        and fresh.total == q.total
    )
    if snapshot.options:
        validate(
            fresh.options
            and snapshot.options.model_dump(exclude={"availability"})
            == fresh.options.model_dump(exclude={"availability"})
        )
    created = now()
    policy = loyalty.active(db, q.outlet)
    row = Order(
        loyalty_policy=policy.id if policy else None,
        id=uuid4(),
        owner=owner,
        key=data.key,
        quote_id=q.id,
        state="pending",
        created=created,
        expires=created + timedelta(minutes=15),
    )
    for line in fresh.lines:
        inventory.allocate(
            db, owner, q.outlet, line.slug, line.sku, line.units, row.id, row.expires
        )
    validate(q.expires > now())
    cart.clear(db, owner, q.outlet, q.version)
    db.add(row)
    emit(db, row, q)
    if q.coupon:
        promotions.redeem(db, q.outlet, owner, q.coupon, row.id)
    planning.plan(
        db,
        row.id,
        q.outlet,
        q.address is not None,
        data.collection_site,
        choices.zone if choices else None,
    )
    rewards.attribute(db, q.outlet, owner, row.id, q.total, data.ref, data.assist, q)
    return render(row, q)


def cancel(db: Session, owner: UUID, id: UUID, data: Cancel) -> CustomerOrderView:
    row = repo.order(db, owner, id, write=True)
    q = repo.quote(db, owner, row.quote_id)
    if row.cancel_key == data.key:
        validate(row.reason == data.reason)
        return render(row, q)
    frozen = QuoteView.model_validate(q).options
    if frozen and frozen.delivery_terms:
        validate(frozen.delivery_terms.cancellations)
    validate(row.state == "pending" and row.expires > now())
    validate(
        not db.scalar(
            select(Order.id).where(Order.owner == owner, Order.cancel_key == data.key)
        )
    )
    inventory.release_order(db, owner, q.outlet, id, False)
    validate(row.expires > now())
    row.state = "cancelled"
    row.cancel_key = data.key
    row.reason = data.reason
    row.closed = now()
    emit(db, row, q)
    return render(row, q)


def expire_one(db: Session) -> bool:
    row = db.scalar(
        select(Order)
        .where(Order.state == "pending", Order.expires <= now())
        .order_by(Order.expires)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if not row:
        return False
    q = repo.quote(db, row.owner, row.quote_id)
    inventory.release_order(db, row.owner, q.outlet, row.id, True)
    row.state = "expired"
    row.closed = row.expires
    emit(db, row, q)
    return True


def history(db: Session, owner: UUID) -> list[CustomerOrderView]:
    return [render(row, q) for row, q in repo.history(db, owner)]


def detail(db: Session, owner: UUID, id: UUID) -> CustomerOrderView:
    row = repo.order(db, owner, id)
    return render(row, repo.quote(db, owner, row.quote_id))


def payment_order(db: Session, id: UUID) -> tuple[Order, Quote]:
    """Internal payment processing locks the order before any inventory changes."""
    row = db.get(Order, id, with_for_update=True)
    if row is None:
        raise HTTPException(404)
    return row, repo.quote(db, row.owner, row.quote_id)


def mark_paid(db: Session, row: Order, q: Quote) -> bool:
    if row.state != "pending" or row.expires <= now():
        return False
    if not inventory.retain_paid_order(db, row.owner, q.outlet, row.id):
        return False
    row.state = "paid"
    emit(db, row, q)
    return True


def mark_refunded(
    db: Session, row: Order, q: Quote, reason: str, *, returned: bool = False
) -> None:
    validate(row.state == "paid")
    if returned:
        rewards.reverse(db, q.outlet, row.id)
    else:
        inventory.release_order(db, row.owner, q.outlet, row.id, False)
    row.state = "refunded"
    row.reason = reason
    row.closed = now()
    emit(db, row, q)


def delivery_notice(db: Session, order: UUID, action: str, version: int) -> None:
    """Queue a buyer inbox milestone without exposing driver, reason or proof."""
    db.add(
        Event(
            id=uuid4(),
            order_id=order,
            state=f"Delivery · {action} · {version}",
            created=now(),
        )
    )
