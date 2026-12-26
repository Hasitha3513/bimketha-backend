from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.packaging.models import Batch

from .commands import now, today
from .models import Allocation, Balance


def available(
    db: Session, outlet: str, products: list[UUID]
) -> dict[tuple[UUID, str, int], int]:
    """Only count physical packs with matching product, SKU and mass."""
    if not products:
        return {}
    expired = (
        select(Allocation.batch, func.sum(Allocation.units).label("qty"))
        .where(
            Allocation.outlet == outlet,
            Allocation.state == "reserved",
            Allocation.expires <= now(),
        )
        .group_by(Allocation.batch)
        .subquery()
    )
    query = (
        select(
            Balance.product,
            Batch.sku,
            Batch.size_g,
            func.sum(
                Balance.units - Balance.reserved + func.coalesce(expired.c.qty, 0)
            ),
        )
        .join_from(Balance, Batch, Batch.id == Balance.batch)
        .outerjoin(expired, expired.c.batch == Balance.batch)
        .where(
            Balance.product.in_(products),
            Balance.outlet == outlet,
            Batch.state == "released",
            ~Batch.held,
            ~Batch.recalled,
            Batch.expiry >= today(),
        )
        .group_by(Balance.product, Batch.sku, Batch.size_g)
    )
    return {
        (product, sku, size): int(total)
        for product, sku, size, total in db.execute(query)
    }
