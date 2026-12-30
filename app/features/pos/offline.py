"""Serialize checks under the outlet POS lock. Never trust a ticket's local time."""

from datetime import timedelta
from decimal import Decimal

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.features.governance import offline as policies
from app.features.governance.boundaries import window
from app.features.governance.roles import current
from app.features.inventory.commands import now

from .models import Action, Receipt, Shift
from .schemas import Bill, OfflineWindow


def status(db: Session, s: Shift) -> OfflineWindow:
    at = now()
    rules, until = policies.effective(db, s.outlet, s.device, at)
    grant = current(db, s.cashier, s.outlet)
    if grant.role in rules.restricted_roles:
        rules = rules.model_copy(update={"enabled": False})
    period = timedelta(minutes=rules.minutes)
    renewed = db.scalar(
        select(func.max(Action.at)).filter_by(
            outlet=s.outlet, kind="renew_offline", target=s.id, actor=s.cashier
        )
    )
    expires = min((renewed or s.opened) + period, grant.expires)
    for deadline in (until, window(grant).end):
        if deadline:
            expires = min(expires, deadline)
    count, total = db.execute(
        select(func.count(), func.coalesce(func.sum(Receipt.total), 0)).where(
            Receipt.offline,
            Receipt.outlet == s.outlet,
            Receipt.device == s.device,
            Receipt.at > at - period,
        )
    ).one()
    return OfflineWindow(
        shift=s.id,
        rules=rules,
        expires=expires,
        server_time=at,
        used=count,
        spent=total,
    )


def enforce(db: Session, s: Shift, b: Bill, total: Decimal) -> None:
    state = status(db, s)
    r = state.rules
    if not r.enabled:
        raise HTTPException(409, "offline_disabled")
    if state.server_time >= state.expires:
        raise HTTPException(409, "offline_expired")
    if (
        b.electronic
        or b.method
        or b.discount
        or b.saving
        or b.redemption
        or b.points
        or (b.member and not r.earn)
        or total > r.receipt
    ):
        raise HTTPException(409, "offline_limit")
    if state.used >= r.tickets or state.spent + total > r.total:
        raise HTTPException(409, "offline_exposure")
