from datetime import date, timedelta
from uuid import UUID, uuid4

from sqlalchemy.orm import Session

from app.features.cart.schemas import Guest
from app.features.cart.service import merge
from app.features.catalog.service import published_pack
from app.features.inventory.commands import check, today

from . import repository as repo
from .models import Entry
from .schemas import Gift, MemberChange, Refill


def create(db: Session, outlet: str, actor: UUID, data: Gift | Refill) -> Entry:
    check(len({(i.slug, i.sku) for i in data.items}) == len(data.items), 422)
    for i in data.items:
        published_pack(db, outlet, i.slug, i.sku)
    if isinstance(data, Refill):
        check(today() <= data.due <= date(9998, 12, 31), 422)
    return repo.create(
        db,
        outlet,
        actor,
        data.action,
        "active" if isinstance(data, Refill) else "ready",
        data.model_dump(mode="json", exclude={"action", "key", "reason"}),
    )


def update(db: Session, row: Entry, data: MemberChange) -> Entry:
    a = data.action
    if a == "collect":
        check((row.kind, row.state) in {("gift", "ready"), ("renewal", "due")})
        if row.parent:
            check(repo.get(db, row.outlet, row.parent, row.owner).state == "active")
        cart = merge(
            db,
            row.owner,
            Guest(outlet=row.outlet, key=uuid4(), items=row.details["items"]),
        )
        repo.change(row, "collected", cart_version=cart.version)
        if row.parent:
            plan = repo.get(db, row.outlet, row.parent, row.owner)
            due = date.fromisoformat(plan.details["due"])
            interval = plan.details["days"]
            due += timedelta(days=interval * (1 + (today() - due).days // interval))
            repo.change(plan, "active", due=str(due))
        return row
    check(row.kind == "plan")
    if a == "prepare":
        due = row.details["due"]
        check(row.state == "active" and due <= str(today()))
        slot = f"{row.id}/{due}"
        return repo.find(db, row.outlet, "renewal", slot) or repo.create(
            db, row.outlet, row.owner, "renewal", "due", row.details, slot, row.id
        )
    allowed = {
        ("active", "pause"): "paused",
        ("paused", "resume"): "active",
        ("active", "cancel"): "cancelled",
        ("paused", "cancel"): "cancelled",
    }
    check((row.state, a) in allowed)
    repo.change(row, allowed[row.state, a])
    if a == "cancel":
        renewal = repo.find(db, row.outlet, "renewal", f"{row.id}/{row.details['due']}")
        if renewal and renewal.state == "due":
            repo.change(renewal, "cancelled")
    return row
