"""Price sandbox packaging separately from eligible merchandise."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.features.delivery import planning
from app.features.inventory.commands import check, lock
from app.features.partners import rewards
from app.features.partners.models import Agreement

from .schemas import Line, QuotedOptions, RequestQuote


def freeze(
    db: Session,
    owner: UUID,
    data: RequestQuote,
    lines: list[Line],
    availability: list[int],
) -> QuotedOptions | None:
    selected = data.selected
    if selected is None:
        return None
    site = None
    if selected.collection_site:
        check(not data.address_id and selected.collection_site != data.outlet, 422)
        planning.snapshot(db, data.outlet, "link", selected.collection_site)
        site = planning.snapshot(db, selected.collection_site, "site", data.outlet)
    check(not selected.assist or selected.ref, 422)
    partner = None
    if selected.ref:
        lock(db, "partners:" + data.outlet)
        check(rewards.store(db, selected.ref).outlet == data.outlet, 404)
        partner = db.get_one(Agreement, selected.ref)
        check(partner.owner != owner, 403)
    fee = Decimal("0.00")
    if gift := selected.gift:
        check(gift.quantity <= sum(x.units for x in lines), 422)
        fee = Decimal("350.00" if gift.kind == "giftpack" else "750.00") * gift.quantity
    return QuotedOptions(
        selected=selected,
        packaging=fee,
        availability=availability,
        site_name=site.name if site else None,
        site_version=site.version if site else None,
        partner_name=partner.terms["name"] if partner else None,
        partner_version=partner.version if partner else None,
    )
