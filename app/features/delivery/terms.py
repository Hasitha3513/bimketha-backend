from decimal import Decimal
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.catalog.schemas import Locale
from app.features.governance import delivery as policies
from app.features.governance.service import require
from app.features.inventory.commands import check, lock
from app.features.orders.schemas import DeliveryTerms, Line, Selections

from .models import Option
from .schemas import DeliveryOption


def change(
    db: Session, actor: UUID, outlet: str, data: policies.Proposal | policies.Approval
) -> policies.Revision:
    require(db, actor, outlet, "manager", area="delivery")
    lock(db, "delivery:" + outlet)
    enabled = {
        (x.kind, x.code)
        for x in db.scalars(select(Option).filter_by(outlet=outlet, enabled=True))
    }
    return policies.change(db, actor, outlet, data, enabled)


def route_for(
    db: Session, outlet: str, address: str, zone: str, revision: policies.Revision
) -> policies.Route | None:
    import re

    route = next((r for r in revision.proposal.terms.routes if r.code == zone), None)
    if not route:
        return None
    for token in (route.province, route.district, route.city, route.postal):
        if token and not re.search(
            r"(?<!\w)" + re.escape(token.casefold()) + r"(?!\w)", address.casefold()
        ):
            return None
    if route.courier and not db.scalar(
        select(Option.id).filter_by(
            outlet=outlet, kind="courier", code=route.courier, enabled=True
        )
    ):
        return None
    return route


def choices(
    db: Session, outlet: str, address: str, rows: list[Option]
) -> list[DeliveryOption]:
    revision = policies.active(db, outlet)
    result = []
    for row in rows:
        option = DeliveryOption.model_validate(row)
        if revision:
            route = route_for(db, outlet, address, row.code, revision)
            if not route:
                continue
            option.rate = route.first
            option.tariff = route
        result.append(option)
    return result


def calculate(
    db: Session,
    outlet: str,
    address: str,
    selected: Selections,
    locale: Locale,
    lines: list[Line],
    net: Decimal,
    packaging: Decimal,
    revision: policies.Revision,
) -> DeliveryTerms:
    policy = revision.proposal.terms
    route = route_for(db, outlet, address, selected.zone or "", revision)
    check(route)
    assert route
    check(selected.slot in route.slots if route.slots else selected.slot is None)
    check(all(line.unit in ("g", "kg") for line in lines))
    grams = sum(
        line.size * line.units * (1000 if line.unit == "kg" else 1) for line in lines
    )
    check(0 < grams <= policy.max_kg * 1000)
    fee = route.first + route.extra * ((grams - 1) // 1000)
    if policy.free_from is not None and net >= policy.free_from:
        fee = Decimal("0.00")
    if selected.cod:
        check(route.cod and net + fee + packaging + policy.cod_fee <= policy.cod_limit)
    return DeliveryTerms(
        version=revision.version,
        grams=grams,
        shipping=fee,
        cod_fee=policy.cod_fee if selected.cod else Decimal("0.00"),
        earliest=route.earliest,
        latest=route.latest,
        courier=route.courier,
        attempts=policy.attempts,
        return_days=policy.return_days,
        damage_hours=policy.damage_hours,
        evidence=policy.evidence,
        cancellations=policy.cancellations,
        notify=policy.notify,
        wording=policy.wording[locale],
    )
