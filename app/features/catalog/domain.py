from datetime import UTC, datetime

from .models import Pack
from .schemas import Locale, Offer, PackView


def priced(pack: Pack, locale: Locale, at: datetime) -> PackView:
    price = pack.price
    label = None
    changes: list[datetime] = []
    for raw in pack.offers:
        offer = Offer.model_validate(raw)
        if not offer.enabled:
            continue
        changes.extend(t.astimezone(UTC) for t in (offer.starts, offer.ends) if t > at)
        if offer.starts <= at < offer.ends:
            candidate = pack.price - offer.saving(pack.price)
            if candidate < price:
                price = candidate
                label = getattr(offer.label, locale)
    return PackView(
        sku=pack.sku,
        size=pack.size,
        unit=pack.unit,
        original=pack.price,
        price=price,
        promotion=label,
        changes_at=min(changes, default=None),
    )
