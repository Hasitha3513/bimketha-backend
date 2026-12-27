from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, or_, select, text
from sqlalchemy.dialects.postgresql import distinct_on
from sqlalchemy.orm import Session

from .models import Alias, CatalogImportEvent, Category, Pack, Product, Revision


def lock(db: Session, outlet: str, slug: str) -> None:
    # An absent slug also needs serialization for concurrent creates.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:scope),hashtext(:slug))"),
        {"scope": "catalog:" + outlet, "slug": slug},
    )


def product(db: Session, outlet: str, slug: str) -> Product | None:
    return db.scalar(
        select(Product).where(Product.outlet == outlet, Product.slug == slug)
    )


def public(
    db: Session,
    outlet: str,
    at: datetime,
    limit: int,
    slug: str | None = None,
    category: str | None = None,
    q: str = "",
    cursor: str | None = None,
    for_checkout: bool = False,
) -> list[tuple[Product, Revision, Category]]:
    query = (
        select(Product, Revision, Category)
        .join_from(
            Product,
            Revision,
            and_(
                Product.published == Revision.id,
                Product.id == Revision.product,
                Product.outlet == Revision.outlet,
            ),
        )
        .join_from(
            Revision,
            Category,
            and_(
                Category.slug == Revision.category, Category.outlet == Revision.outlet
            ),
        )
        .where(
            Product.outlet == outlet,
            Category.enabled,
            or_(Revision.starts.is_(None), Revision.starts <= at),
            or_(Revision.ends.is_(None), Revision.ends > at),
        )
    )
    if for_checkout:
        query = query.with_for_update(read=True)
    if slug:
        query = query.where(Product.slug == slug)
    if category:
        query = query.where(Revision.category == category)
    if q.strip():
        query = query.where(
            Revision.search_text.contains(q.strip().casefold(), autoescape=True)
        )
    if cursor:
        query = query.where(Product.slug > cursor)
    return [
        (p, r, c) for p, r, c in db.execute(query.order_by(Product.slug).limit(limit))
    ]


def packs(db: Session, ids: list[UUID]) -> dict[UUID, list[Pack]]:
    result: dict[UUID, list[Pack]] = {}
    for pack in db.scalars(
        select(Pack).where(Pack.revision.in_(ids)).order_by(Pack.position)
    ):
        result.setdefault(pack.revision, []).append(pack)
    return result


def import_batches(db: Session, outlet: str, page: int) -> list[CatalogImportEvent]:
    latest = (
        select(CatalogImportEvent.id)
        .where(CatalogImportEvent.outlet == outlet)
        .ext(distinct_on(CatalogImportEvent.batch))
        .order_by(CatalogImportEvent.batch, CatalogImportEvent.version.desc())
    )
    return list(
        db.scalars(
            select(CatalogImportEvent)
            .where(CatalogImportEvent.id.in_(latest))
            .order_by(CatalogImportEvent.at.desc(), CatalogImportEvent.id)
            .offset(page * 20)
            .limit(20)
        )
    )


def import_steps(db: Session, outlet: str, batch: UUID) -> list[CatalogImportEvent]:
    return list(
        db.scalars(
            select(CatalogImportEvent)
            .where(
                CatalogImportEvent.outlet == outlet, CatalogImportEvent.batch == batch
            )
            .order_by(CatalogImportEvent.version)
        )
    )


def existing_skus(db: Session, outlet: str, skus: set[str]) -> set[str]:
    return set(
        db.scalars(
            select(Pack.sku)
            .join(Revision, Revision.id == Pack.revision)
            .where(Revision.outlet == outlet, Pack.sku.in_(skus))
        )
    )


def import_sources(
    db: Session, outlet: str, slugs: set[str], categories: set[str]
) -> tuple[set[str], dict[str, int]]:
    products = set(
        db.scalars(
            select(Product.slug).where(
                Product.outlet == outlet, Product.slug.in_(slugs)
            )
        )
    )
    versions = {
        slug: version
        for slug, version in db.execute(
            select(Category.slug, Category.version).where(
                Category.outlet == outlet, Category.slug.in_(categories)
            )
        )
    }
    products.update(
        db.scalars(
            select(Alias.slug).where(Alias.outlet == outlet, Alias.slug.in_(slugs))
        )
    )
    return products, versions


def live_asset(db: Session, outlet: str, path: str) -> bool:
    now = datetime.now(UTC)
    return (
        db.scalar(
            select(Product.id)
            .join(Revision, Revision.id == Product.published)
            .join(
                Category,
                and_(
                    Category.outlet == Product.outlet,
                    Category.slug == Revision.category,
                ),
            )
            .where(
                Product.outlet == outlet,
                Category.enabled,
                Revision.media.contains([path]),
                or_(Revision.starts.is_(None), Revision.starts <= now),
                or_(Revision.ends.is_(None), Revision.ends > now),
            )
            .limit(1)
        )
        is not None
    )


def resolve(db: Session, outlet: str, slug: str) -> str:
    alias = db.get(Alias, (outlet, slug))
    return db.get_one(Product, alias.product).slug if alias else slug
