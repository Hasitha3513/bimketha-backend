from datetime import datetime
from uuid import UUID

from sqlalchemy import and_, or_, select, text
from sqlalchemy.orm import Session

from .models import Category, Pack, Product, Revision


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
