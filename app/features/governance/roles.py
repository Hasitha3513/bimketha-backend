"""D10 outlet permissions. Feature names and eligible lanes are server-owned."""

from datetime import UTC, datetime
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.identity.service import active_account

from . import boundaries as bounds
from .audit import record
from .models import Grant, Policy
from .repository import latest
from .schemas import RoleChange, RoleDecision, RolePanel, RoleRow, RoleVersion, Switch

ADMINS = ("business_owner", "super_admin")
LEGACY = ("manager", "warehouse", "editor", "reviewer", "cashier", "driver")
# A lane is the existing feature's authorization contract, not a global role.
AREAS = {
    "records": ["manager", "reviewer"],
    "workforce": ["manager", "reviewer"],
    "catalog": ["manager", "editor", "reviewer"],
    "inventory": ["manager", "warehouse", "reviewer"],
    "warehouse": ["manager", "warehouse", "reviewer"],
    "packaging": ["manager", "warehouse", "reviewer"],
    "delivery": ["manager", "warehouse", "driver", "cashier", "reviewer"],
    "pos": ["manager", "cashier", "reviewer"],
    "finance": ["manager", "cashier", "reviewer"],
    "payments": ["manager", "reviewer"],
    "orders": ["manager", "reviewer"],
    "customers": ["manager", "reviewer"],
    "engagement": ["manager", "reviewer"],
    "partners": ["manager", "reviewer"],
    "operations": ["manager", "reviewer"],
    "commercial": ["manager", "reviewer"],
    "identity": ["manager", "reviewer"],
    "policies": ["manager", "editor", "reviewer"],
    "audit": ["manager"],
    "exports": ["manager"],
}


# Additional gates never confer access to the underlying feature.
GATES = {
    "publish_products": "catalog",
    "place_purchase_orders": "warehouse",
    "view_supply_costs": "warehouse",
    "receive_goods": "warehouse",
    "approve_goods": "warehouse",
    "adjust_counts": "inventory",
    "approve_counts": "inventory",
    "transfer_stock": "inventory",
    "write_off": "inventory",
    "pack_goods": "packaging",
    "release_batch": "packaging",
    "manage_register": "pos",
    "cash_movements": "pos",
    "request_reversal": "pos",
    "review_pos_requests": "pos",
    "close_day": "pos",
    "review_payments": "payments",
    "enter_payroll": "workforce",
}
COMMANDS = {
    "warehouse": {
        "order": "place_purchase_orders",
        "offer": "place_purchase_orders",
        "supplier": "place_purchase_orders",
        "receive": "receive_goods",
        "approve_receipt": "approve_goods",
        "reject_receipt": "approve_goods",
        "award": "approve_goods",
    },
    "inventory": {
        "count": "adjust_counts",
        "approve_count": "approve_counts",
        "reject_count": "approve_counts",
        "discard_damage": "write_off",
        **dict.fromkeys(
            ("transfer", "accept", "dispatch", "receive_transfer", "cancel_transfer"),
            "transfer_stock",
        ),
    },
    "packaging": {
        "pack": "pack_goods",
        "release": "release_batch",
        "reject": "release_batch",
    },
    "pos": {
        "configure": "manage_register",
        "cash_in": "cash_movements",
        "cash_out": "cash_movements",
        "reverse": "request_reversal",
        "exchange": "request_reversal",
        "close_day": "close_day",
        **dict.fromkeys(("approve", "reject", "post"), "review_pos_requests"),
    },
    "catalog": {"release": "publish_products"},
    "payments": {"review": "review_payments"},
    "workforce": {"payroll": "enter_payroll"},
}


def lanes(role: str, areas: str) -> dict[str, str]:
    return dict.fromkeys(areas.split(), role)


def legacy(role: str) -> dict[str, str]:
    return {k: role for k, v in AREAS.items() if role in v}


SUPPLY = "inventory warehouse packaging"
DEFAULTS = {
    **{r: legacy("manager") for r in ADMINS},
    "general_manager": lanes(
        "manager",
        SUPPLY
        + " catalog delivery pos orders customers engagement partners payments audit",
    ),
    "branch_manager": lanes("manager", "inventory delivery pos orders customers audit"),
    "supervisor": {"pos": "cashier", "inventory": "view", "delivery": "cashier"},
    "cashier": legacy("cashier"),
    "inventory_manager": lanes("manager", SUPPLY),
    "warehouse_manager": lanes("manager", SUPPLY + " delivery"),
    "storekeeper": lanes("warehouse", SUPPLY + " delivery"),
    "packing_officer": {"packaging": "warehouse", "inventory": "view"},
    "procurement_officer": {"warehouse": "warehouse", "inventory": "view"},
    "finance_officer": {"finance": "manager", "payments": "reviewer"},
    "hr_payroll_officer": {"workforce": "manager"},
    "catalog_editor": {"catalog": "editor"},
    "marketing_officer": {"engagement": "manager"},
    "order_support_officer": {"orders": "reviewer", "delivery": "view"},
    "dispatch_coordinator": {"delivery": "warehouse"},
    "driver": legacy("driver"),
    "independent_reviewer": legacy("reviewer"),
    "auditor": lanes("view", "records audit finance payments inventory"),
}
RESTRICTED = {
    "catalog_editor": {"publish_products"},
    "storekeeper": {
        "view_supply_costs",
        "place_purchase_orders",
        "approve_goods",
        "approve_counts",
        "write_off",
        "release_batch",
    },
    "procurement_officer": {"receive_goods", "approve_goods"},
    "warehouse_manager": {"write_off"},
    "branch_manager": {"write_off"},
}
for profile, rights in DEFAULTS.items():
    for gate, parent in GATES.items():
        if rights.get(parent) not in (None, "view") and gate not in RESTRICTED.get(
            profile, set()
        ):
            rights[gate] = "allow"

ASSIGNABLE = sorted((set(DEFAULTS) | set(LEGACY)) - {"manager", *ADMINS})
# ':' is deliberately outside the public policy Key grammar.
PREFIX = "d10:"


def current(db: Session, account: UUID, outlet: str) -> Grant:
    g = db.scalar(
        select(Grant).filter_by(account=account, outlet=outlet).with_for_update()
    )
    if not g or g.revoked or g.expires <= datetime.now(UTC) or not bounds.on_duty(g):
        raise HTTPException(403)
    return g


def admin(db: Session, actor: UUID, outlet: str) -> Grant:
    g = current(db, actor, outlet)
    if g.role not in ADMINS:
        raise HTTPException(403)
    return g


def configured(db: Session, g: Grant) -> dict[str, str]:
    if g.role not in DEFAULTS:
        return legacy(g.role)
    row = db.scalar(
        select(Policy)
        .where(
            Policy.outlet == g.outlet,
            Policy.key == PREFIX + g.role,
            Policy.approved_by.is_not(None),
        )
        .order_by(Policy.version.desc())
        .limit(1)
    )
    return (
        RoleChange.model_validate_json(row.content).permissions
        if row
        else DEFAULTS[g.role]
    )


def access(db: Session, g: Grant) -> dict[str, str]:
    rights = configured(db, g).copy()
    if g.role == "super_admin" and not bounds.elevated(db, g):
        for field in bounds.SENSITIVE:
            rights.pop(field, None)
    scope = bounds.window(g)
    if scope.bins:
        # Outlet-wide operations cannot safely run on a partial stock ledger.
        for key in (
            "delivery",
            "records",
            "exports",
            "pos",
            "orders",
            "finance",
            "operations",
            "commercial",
            "engagement",
            "audit",
            "partners",
        ):
            rights.pop(key, None)
    if scope.start or scope.device:
        for key in (
            "records",
            "exports",
            "finance",
            "audit",
            "operations",
            "commercial",
            "engagement",
            "workforce",
        ):
            rights.pop(key, None)
    return rights


def supply_costs(db: Session, actor: UUID, outlet: str) -> bool:
    grant = current(db, actor, outlet)
    return (
        grant.role not in DEFAULTS
        or access(db, grant).get("view_supply_costs") == "allow"
    )


def effective(
    db: Session, g: Grant, area: str, roles: tuple[str, ...], action: str = ""
) -> str | None:
    if area == "personal":
        return g.role
    if area == "staff":
        return "manager" if g.role in (*ADMINS, "manager") else None
    rights = access(db, g)
    gate = COMMANDS.get(area, {}).get(action)
    if g.role in DEFAULTS and gate and rights.get(gate) != "allow":
        return None
    lane = rights.get(area)
    if (
        lane == "view"
        and db.info.get("read")
        and db.info.get("actor") == g.account
        and area != "exports"
    ):
        lane = "reviewer" if "reviewer" in roles else "manager"
    if lane in roles:
        return lane
    if g.role in ADMINS and lane == "manager" and roles:
        return roles[0]
    return None


def switch(db: Session, actor: UUID, outlet: str, data: Switch) -> None:
    g = current(db, actor, outlet)
    if (
        data.role not in ASSIGNABLE
        or data.role not in g.assigned
        or g.role == data.role
    ):
        raise HTTPException(403)
    record(db, actor, f"role.switch.{g.role}.{data.role}", g.id, outlet, data.reason)
    g.role = data.role


def panel(db: Session, actor: UUID, outlet: str) -> RolePanel:
    admin(db, actor, outlet)
    rows = []
    revisions = list(
        db.scalars(
            select(Policy)
            .where(Policy.outlet == outlet, Policy.key.startswith(PREFIX))
            .order_by(Policy.version.desc())
        )
    )
    for role, defaults in DEFAULTS.items():
        history = [p for p in revisions if p.key == PREFIX + role]
        head = history[0] if history else None
        live = next((p for p in history if p.approved_by), None)
        draft = head if head and not head.approved_by else None
        rows.append(
            RoleRow(
                history=[
                    RoleVersion(
                        version=p.version,
                        author=p.author,
                        approved_by=p.approved_by,
                        change=RoleChange.model_validate_json(p.content),
                    )
                    for p in history
                    if p.approved_by
                ][:10],
                role=role,
                defaults=defaults,
                limits=bounds.caps(role, live),
                default_limits=bounds.defaults(role),
                permissions=RoleChange.model_validate_json(live.content).permissions
                if live
                else defaults,
                version=head.version if head else 0,
                active=live.version if live else 0,
                pending=RoleChange.model_validate_json(draft.content)
                if draft
                else None,
                author=draft.author if draft else None,
                revision=draft.id if draft else None,
            )
        )
    return RolePanel(areas=AREAS, gates=GATES, roles=rows, assignable=ASSIGNABLE)


def propose(db: Session, actor: UUID, outlet: str, role: str, data: RoleChange) -> None:
    admin(db, actor, outlet)
    if role not in DEFAULTS:
        raise HTTPException(422)
    if data.limits is not None and (
        set(data.limits) != set(bounds.KEYS) or (data.limits["discount"] or 0) > 100
    ):
        raise HTTPException(422)
    for key, value in data.permissions.items():
        if key in GATES:
            if value != "allow" or data.permissions.get(GATES[key]) in (None, "view"):
                raise HTTPException(422)
        elif key not in AREAS or (
            value not in AREAS[key] and not (value == "view" and key != "exports")
        ):
            raise HTTPException(422)
    key = PREFIX + role
    head = latest(db, outlet, key)
    if (head.version if head else 0) != data.version:
        raise HTTPException(409)
    if data.limits is None:
        active = db.scalar(
            select(Policy)
            .filter_by(outlet=outlet, key=key)
            .where(Policy.approved_by.is_not(None))
            .order_by(Policy.version.desc())
            .limit(1)
        )
        data = data.model_copy(update={"limits": bounds.caps(role, active)})
    p = Policy(
        key=key,
        outlet=outlet,
        author=actor,
        version=data.version + 1,
        content=data.model_dump_json(),
    )
    db.add(p)
    db.flush()
    record(db, actor, "role.proposed." + role, p.id, outlet, data.reason)


def confirm(
    db: Session, actor: UUID, outlet: str, role: str, data: RoleDecision
) -> None:
    admin(db, actor, outlet)
    if role not in DEFAULTS:
        raise HTTPException(422)
    p = latest(db, outlet, PREFIX + role)
    if not p or p.id != data.revision or p.approved_by:
        raise HTTPException(409)
    if actor == p.author:
        raise HTTPException(403)
    active_account(db, p.author)
    admin(db, p.author, outlet)
    p.approved_by = actor
    record(db, actor, "role.approved." + role, p.id, outlet, data.reason)
