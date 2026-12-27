from uuid import UUID

from sqlalchemy.orm import Session

from app.features.catalog.schemas import Locale
from app.features.catalog.service import listing, published_pack
from app.features.governance.audit import record
from app.features.inventory.commands import check, lock

from .member_schemas import Interest, InterestsView, MemberPreferences
from .models import Interests
from .service import saved


def settings(
    db: Session,
    outlet: str,
    actor: UUID,
    locale: Locale,
    data: MemberPreferences | Interest | None = None,
) -> InterestsView:
    lock(db, f"interests:{outlet}/{actor}")
    row = db.get(Interests, (actor, outlet)) or Interests(
        owner=actor,
        outlet=outlet,
        version=0,
        history=False,
        alerts=False,
        offers=False,
        recent=[],
        watches=[],
    )
    if data:
        check(data.version == row.version)
        if isinstance(data, MemberPreferences):
            row.history, row.alerts, row.offers = data.history, data.alerts, data.offers
            if not row.history:
                row.recent = []
            if not row.alerts:
                row.watches = []
            row.version += 1
            record(db, actor, "customer.preferences", actor, outlet, str(row.version))
        elif data.action == "visit":
            check(row.history, 403)
            published_pack(db, outlet, data.slug)
            row.recent = [data.slug, *[s for s in row.recent if s != data.slug][:9]]
        else:
            check(row.alerts, 403)
            watches = [s for s in row.watches if s != data.slug]
            if data.action == "watch":
                published_pack(db, outlet, data.slug)
                check(len(watches) < 20)
                watches.append(data.slug)
            row.watches = watches
            row.version += 1
        db.add(row)
        db.flush()
    # In-app only. Re-evaluate the live catalog at read time with no external send queue.
    choices = (
        set(row.recent + [s.slug for s in saved(db, actor, outlet)[:20]])
        if row.offers
        else set()
    )
    notices = []
    suggestions = []
    for slug in sorted(choices.union(row.watches)):
        products = listing(db, outlet, locale, 1, slug=slug).items
        if not products:
            continue
        item = products[0]
        if slug in row.watches and any(p.available > 0 for p in item.packs):
            notices.append(slug)
        if slug in choices and any(p.promotion for p in item.packs):
            suggestions.append(slug)
    return InterestsView(
        version=row.version,
        history=row.history,
        alerts=row.alerts,
        offers=row.offers,
        recent=row.recent,
        watches=row.watches,
        notices=notices,
        suggestions=suggestions,
    )
