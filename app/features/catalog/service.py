from datetime import UTC, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.inventory.availability import available

from . import assets
from . import repository as repo
from .domain import priced
from .models import Alias, Category, Pack, Product, Revision
from .schemas import (
    CatalogAlias,
    CategoryEdit,
    CategoryState,
    CategoryView,
    Change,
    DraftSnapshot,
    EditView,
    Locale,
    PackEdit,
    Page,
    ProductDraft,
    ProductView,
    RevisionData,
    Shelf,
    ShelfItem,
    State,
)


def category_edit(
    db: Session, actor: UUID, outlet: str, slug: str, data: CategoryEdit
) -> CategoryState:
    require(db, actor, outlet, "editor", "manager", area="catalog")
    repo.lock(db, outlet, slug)
    category = db.get(Category, (outlet, slug))
    if (category.version if category else 0) != data.version:
        raise HTTPException(409)
    if not category:
        category = Category(outlet=outlet, slug=slug)
        db.add(category)
    category.version = data.version + 1
    category.name = data.name.model_dump()
    category.enabled = data.enabled
    db.flush()
    record(db, actor, "catalog.category", category.id, outlet, data.reason)
    return CategoryState.model_validate(category)


def categories(db: Session, outlet: str, locale: Locale) -> list[CategoryView]:
    rows = db.scalars(
        select(Category)
        .where(Category.outlet == outlet, Category.enabled)
        .order_by(Category.slug)
    )
    return [CategoryView(slug=c.slug, name=c.name[locale]) for c in rows]


def save(db: Session, actor: UUID, outlet: str, slug: str, data: ProductDraft) -> State:
    require(db, actor, outlet, "editor", "manager", area="catalog")
    repo.lock(db, outlet, "@product-writes")
    repo.lock(db, outlet, slug)
    p = repo.product(db, outlet, slug)
    if (p.version if p else 0) != data.version:
        raise HTTPException(409)
    if db.get(Alias, (outlet, slug)):
        raise HTTPException(409)
    for path in data.media:
        assets.validate(db, outlet, path)
    if not db.get(Category, (outlet, data.category)):
        raise HTTPException(404)
    if not p:
        p = Product(outlet=outlet, slug=slug)
        db.add(p)
    p.version = data.version + 1
    p.draft = uuid4()
    db.flush()
    name = data.name.model_dump()
    description = data.description.model_dump()
    words = [slug, *name.values(), *description.values(), *(x.sku for x in data.packs)]
    db.add(
        Revision(
            id=p.draft,
            product=p.id,
            outlet=outlet,
            version=p.version,
            category=data.category,
            name=name,
            description=description,
            search_text=" ".join(words).casefold(),
            media=data.media,
            starts=data.starts,
            ends=data.ends,
        )
    )
    db.flush()
    for position, pack in enumerate(data.packs):
        db.add(
            Pack(
                revision=p.draft,
                position=position,
                sku=pack.sku,
                size=pack.size,
                unit=pack.unit,
                price=pack.price,
                offers=[o.model_dump(mode="json") for o in pack.offers],
            )
        )
    record(db, actor, "catalog.draft", p.draft, outlet, data.reason)
    return State.model_validate(p)


def edit_view(db: Session, actor: UUID, outlet: str, slug: str) -> EditView:
    require(db, actor, outlet, "editor", "manager", area="catalog")
    p = repo.product(db, outlet, slug)
    if not p:
        raise HTTPException(404)
    r = db.get(Revision, p.draft)
    if not r or r.product != p.id:
        raise HTTPException(404)
    packs = [
        PackEdit.model_validate(x, from_attributes=True)
        for x in repo.packs(db, [p.draft])[p.draft]
    ]
    return EditView(
        **State.model_validate(p).model_dump(),
        category=r.category,
        name=r.name,
        description=r.description,
        media=r.media,
        starts=r.starts,
        ends=r.ends,
        packs=packs,
    )


def release(
    db: Session, actor: UUID, outlet: str, slug: str, data: Change, publish: bool
) -> State:
    require(db, actor, outlet, "editor", "manager", area="catalog", action="release")
    repo.lock(db, outlet, slug)
    p = repo.product(db, outlet, slug)
    if not p:
        raise HTTPException(404)
    target = p.draft if publish else None
    if p.version != data.version or p.published == target:
        raise HTTPException(409)
    p.published = target
    p.version += 1
    record(
        db,
        actor,
        "catalog.publish" if publish else "catalog.unpublish",
        target or p.id,
        outlet,
        data.reason,
    )
    return State.model_validate(p)


def listing(
    db: Session,
    outlet: str,
    locale: Locale,
    limit: int,
    category: str | None = None,
    q: str = "",
    cursor: str | None = None,
    slug: str | None = None,
    for_checkout: bool = False,
) -> Page:
    at = datetime.now(UTC)
    rows = repo.public(
        db, outlet, at, limit + 1, slug, category, q, cursor, for_checkout
    )
    packs = repo.packs(db, [r.id for _, r, _ in rows[:limit]])
    items = [
        ProductView(
            id=p.id,
            slug=p.slug,
            revision=r.id,
            name=r.name[locale],
            description=r.description[locale],
            media=r.media,
            ends=r.ends,
            category=CategoryView(slug=c.slug, name=c.name[locale]),
            packs=[priced(pack, locale, at) for pack in packs[r.id]],
        )
        for p, r, c in rows[:limit]
    ]
    totals = available(db, outlet, [item.id for item in items])
    for item in items:
        for variant in item.packs:
            grams = variant.size * {"kg": 1000, "g": 1}.get(variant.unit, 0)
            variant.available = totals.get((item.id, variant.sku, grams), 0)
    return Page(items=items, next_cursor=items[-1].slug if len(rows) > limit else None)


def category_list(db: Session, actor: UUID, outlet: str) -> list[CategoryState]:
    require(db, actor, outlet, "editor", "manager", area="catalog")
    return [
        CategoryState.model_validate(c)
        for c in db.scalars(
            select(Category).where(Category.outlet == outlet).order_by(Category.slug)
        )
    ]


def published_pack(
    db: Session, outlet: str, slug: str, sku: str | None = None
) -> tuple[UUID, int]:
    """Resolve a live catalog identity and normalize a mass variant to grams."""
    rows = repo.public(db, outlet, datetime.now(UTC), 1, slug=slug)
    if not rows:
        raise HTTPException(404)
    product, revision, _ = rows[0]
    if sku is None:
        return product.id, 0
    pack = db.get(Pack, (revision.id, sku))
    if not pack or pack.unit not in ("g", "kg"):
        raise HTTPException(409)
    return product.id, pack.size * (1000 if pack.unit == "kg" else 1)


def shelf(db: Session, outlet: str, cursor: str | None) -> Shelf:
    page = listing(db, outlet, "en", 40, cursor=cursor)
    items = []
    for product in page.items:
        revision = db.get_one(Revision, product.revision)
        for pack in product.packs:
            items.append(
                ShelfItem(
                    title=revision.name,
                    sku=pack.sku,
                    img=product.media[0],
                    size=f"{pack.size} {pack.unit}",
                    price=pack.price.quantize(Decimal("0.01")),
                )
            )
    return Shelf(
        outlet=outlet,
        saved=datetime.now(UTC),
        items=items,
        next_cursor=page.next_cursor,
    )


def product_states(db: Session, actor: UUID, outlet: str) -> list[State]:
    require(db, actor, outlet, "editor", "manager", area="catalog")
    return [
        State.model_validate(p)
        for p in db.scalars(
            select(Product).filter_by(outlet=outlet).order_by(Product.slug)
        )
    ]


def history(db: Session, actor: UUID, outlet: str, slug: str) -> list[DraftSnapshot]:
    require(db, actor, outlet, "editor", "manager", area="catalog")
    p = repo.product(db, outlet, slug)
    if not p:
        raise HTTPException(404)
    rows = list(
        db.scalars(
            select(Revision)
            .filter_by(product=p.id, outlet=outlet)
            .order_by(Revision.version.desc())
        )
    )
    packs = repo.packs(db, [r.id for r in rows])
    return [
        DraftSnapshot(
            revision=r.id,
            version=r.version,
            draft=RevisionData(
                version=p.version,
                reason=f"Restore revision {r.version}",
                category=r.category,
                name=r.name,
                description=r.description,
                media=r.media,
                starts=r.starts,
                ends=r.ends,
                packs=[
                    PackEdit.model_validate(v, from_attributes=True)
                    for v in packs[r.id]
                ],
            ),
        )
        for r in rows
    ]


def alias(
    db: Session, actor: UUID, outlet: str, slug: str, data: CatalogAlias
) -> State:
    require(db, actor, outlet, "manager", "editor", area="catalog")
    repo.lock(db, outlet, "@product-writes")
    p = repo.product(db, outlet, data.slug)
    if not p:
        raise HTTPException(404)
    if repo.product(db, outlet, slug) or db.get(Alias, (outlet, slug)):
        raise HTTPException(409)
    db.add(Alias(outlet=outlet, slug=slug, product=p.id))
    record(db, actor, "catalog.alias." + slug, p.id, outlet, data.reason)
    return State.model_validate(p)


def offers(
    db: Session,
    outlet: str,
    locale: Locale,
    category: str | None,
    q: str,
    cursor: str | None,
) -> Page:
    # Continue through ordinary catalog pages so inactive offers never fill a page.
    results: list[ProductView] = []
    while True:
        page = listing(db, outlet, locale, 50, category, q, cursor)
        for item in page.items:
            active = [p for p in item.packs if p.promotion]
            if active:
                if len(results) == 20:
                    return Page(items=results, next_cursor=results[-1].slug)
                results.append(item.model_copy(update={"packs": active}))
        if not page.next_cursor:
            return Page(items=results, next_cursor=None)
        cursor = page.next_cursor
