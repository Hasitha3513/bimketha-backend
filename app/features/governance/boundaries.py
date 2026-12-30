"""Time, location and financial constraints evaluated on stored business facts."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.identity.models import Account

from .audit import record
from .models import Grant, Policy
from .schemas import Elevation, LimitKey, Limits, RoleChange, Scope, ScopeChange

KEYS: tuple[LimitKey, ...] = (
    "discount",
    "cancellation",
    "refund",
    "purchase",
    "expense",
    "stock",
    "write_off",
)
SENSITIVE = {
    "finance",
    "workforce",
    "exports",
    "records",
    "payments",
    "commercial",
    "operations",
    "view_supply_costs",
    "partners",
}


def defaults(role: str) -> Limits:
    if role in (
        "business_owner",
        "super_admin",
        "manager",
        "reviewer",
        "general_manager",
    ):
        result: Limits = dict.fromkeys(KEYS, None)
        if role == "general_manager":
            result.update(
                {
                    "refund": Decimal(50000),
                    "purchase": Decimal(250000),
                    "expense": Decimal(50000),
                    "write_off": Decimal(25000),
                }
            )
        return result
    limits: Limits = dict.fromkeys(KEYS, Decimal(0))
    if role == "branch_manager":
        limits.update(
            {
                "discount": Decimal(10),
                "cancellation": Decimal(25000),
                "refund": Decimal(10000),
                "purchase": Decimal(50000),
                "expense": Decimal(10000),
                "stock": Decimal(10000),
            }
        )
    if role == "supervisor":
        limits.update({"discount": Decimal(5), "cancellation": Decimal(5000)})
    if role == "warehouse_manager":
        limits.update({"stock": Decimal(10000), "purchase": Decimal(50000)})
    if role == "inventory_manager":
        limits.update({"stock": Decimal(100000), "write_off": Decimal(5000)})
    return limits


def caps(role: str, row: Policy | None) -> Limits:
    if row:
        values = RoleChange.model_validate_json(row.content).limits
        if values is not None:
            return values
    return defaults(role)


def window(g: Grant) -> Scope:
    return Scope.model_validate(g.boundaries.get("scope", {}))


def on_duty(g: Grant) -> bool:
    w = window(g)
    return not w.start or bool(w.end and w.start <= datetime.now(UTC) < w.end)


def until(g: Grant) -> datetime | None:
    raw = g.boundaries.get("until")
    return datetime.fromisoformat(str(raw)) if raw else None


def elevated(db: Session, g: Grant) -> bool:
    end = until(g)
    if not end or end <= datetime.now(UTC):
        return False
    return (
        db.scalar(
            select(Grant.id)
            .join(Account, Account.id == Grant.account)
            .where(
                Grant.id == UUID(str(g.boundaries["owner"])),
                Grant.outlet == g.outlet,
                Grant.role == "business_owner",
                ~Grant.revoked,
                Grant.expires >= end,
                Account.active,
            )
        )
        is not None
    )


def validate(db: Session, outlet: str, scope: Scope, expires: datetime) -> None:
    from app.features.warehouse.models import StorageBin

    if scope.end and (scope.end > expires or scope.end <= datetime.now(UTC)):
        raise HTTPException(422)
    if scope.bins and set(
        db.scalars(
            select(StorageBin.code)
            .filter_by(outlet=outlet)
            .where(StorageBin.code.in_(scope.bins))
        )
    ) != set(scope.bins):
        raise HTTPException(422)


def change(
    db: Session, actor: UUID, outlet: str, grant_id: UUID, data: ScopeChange | Elevation
) -> None:
    from .roles import ADMINS, admin

    manager = admin(db, actor, outlet)
    g = db.scalar(select(Grant).filter_by(outlet=outlet, id=grant_id).with_for_update())
    now = datetime.now(UTC)
    if not g or g.revoked or g.expires <= now:
        raise HTTPException(404)
    if g.account == actor:
        raise HTTPException(403)
    if g.boundaries.get("version", 0) != data.version:
        raise HTTPException(409)
    if isinstance(data, Elevation):
        if manager.role != "business_owner" or g.role != "super_admin":
            raise HTTPException(403)
        end = min(now + timedelta(minutes=data.minutes), g.expires, manager.expires)
        g.boundaries = {
            "version": data.version + 1,
            "owner": str(manager.id),
            "until": end.isoformat() if data.minutes else None,
        }
        action = "sensitive." + str(data.minutes)
    else:
        if g.role in ADMINS or g.role == "manager" or g.expires > manager.expires:
            raise HTTPException(403)
        validate(db, outlet, data.scope, g.expires)
        g.boundaries = {
            "version": data.version + 1,
            "scope": data.scope.model_dump(mode="json"),
        }
        action = "scope.changed"
    record(db, actor, action, g.id, outlet, data.reason)


def enforce(
    db: Session,
    actor: UUID,
    outlet: str,
    key: LimitKey,
    value: Decimal,
    base: Decimal = Decimal(1),
) -> None:
    from .roles import PREFIX, current

    grant = current(db, actor, outlet)
    live = db.scalar(
        select(Policy)
        .filter_by(outlet=outlet, key=PREFIX + grant.role)
        .where(Policy.approved_by.is_not(None))
        .order_by(Policy.version.desc())
        .limit(1)
    )
    cap = caps(grant.role, live)[key]
    if base <= 0 or value < 0 or (cap is not None and (cap == 0 or value > cap * base)):
        raise HTTPException(403)
