"""Price sandbox packaging separately from eligible merchandise."""

from decimal import Decimal
from uuid import UUID

from sqlalchemy.orm import Session

from app.features.delivery import planning, terms
from app.features.governance import delivery as policies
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
    net: Decimal,
) -> QuotedOptions | None:
    from app.features.customers.service import owned

    selected = data.selected
    zone = None
    policy = None
    if data.address_id:
        lock(db, "delivery:" + data.outlet)
        policy = policies.active(db, data.outlet)
        if policy or planning.configured(db, data.outlet):
            check(selected and selected.zone)
            assert selected and selected.zone
            address = owned(db, owner, data.address_id)
            check(
                any(
                    z.code == selected.zone
                    for z in planning.zones(db, data.outlet, address.address)
                )
            )
            zone = planning.snapshot(db, data.outlet, "zone", selected.zone)
    if selected and selected.zone:
        check(zone, 422)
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
    check(policy or not (selected.cod or selected.slot), 422)
    delivery = (
        terms.calculate(
            db,
            data.outlet,
            address.address,
            selected,
            data.locale,
            lines,
            net,
            fee,
            policy,
        )
        if policy
        else None
    )
    return QuotedOptions(
        delivery_terms=delivery,
        selected=selected,
        delivery_fee=delivery.shipping + delivery.cod_fee
        if delivery
        else zone.rate
        if zone
        else Decimal("0.00"),
        zone_version=zone.version if zone else None,
        zone_name=zone.name if zone else None,
        packaging=fee,
        availability=availability,
        site_name=site.name if site else None,
        site_version=site.version if site else None,
        partner_name=partner.terms["name"] if partner else None,
        partner_version=partner.version if partner else None,
    )
