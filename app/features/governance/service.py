from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import desc, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.features.identity.schemas import Membership
from app.features.identity.service import active_account

from . import boundaries as bounds
from . import roles as permissions
from .audit import record
from .models import Audit, Grant, Policy
from .repository import latest
from .schemas import Assignment, Delegation, Draft, Event, Revision, Scope, Staff


def now() -> datetime:
    return datetime.now(UTC)


def memberships(db: Session, account: UUID) -> list[Membership]:
    rows = db.scalars(
        select(Grant)
        .where(Grant.account == account, ~Grant.revoked, Grant.expires > now())
        .order_by(Grant.outlet)
    )
    return [
        Membership(
            outlet=g.outlet,
            role=g.role,
            expires=g.expires,
            assigned=g.assigned or [g.role],
            access=permissions.access(db, g),
        )
        for g in rows
        if bounds.on_duty(g)
    ]


def require(
    db: Session, actor: UUID, outlet: str, *roles: str, area: str, action: str = ""
) -> Grant:
    grant = permissions.current(db, actor, outlet)
    lane = permissions.effective(db, grant, area, roles, action)
    if not lane:
        raise HTTPException(403)
    if lane == grant.role:
        return grant
    # Return the feature's role without mutating the persisted assignment.
    return Grant(
        id=grant.id,
        account=actor,
        outlet=outlet,
        expires=grant.expires,
        role=lane,
        revoked=False,
        assigned=grant.assigned,
    )


def staff(db: Session, g: Grant) -> Staff:
    account = active_account(db, g.account)
    return Staff(
        scope=bounds.window(g),
        sensitive_until=bounds.until(g) if bounds.elevated(db, g) else None,
        version=int(str(g.boundaries.get("version", 0))),
        assigned=g.assigned or [g.role],
        id=g.id,
        account=g.account,
        name=account.name,
        role=g.role,
        expires=g.expires,
    )


def assign(db: Session, actor: UUID, outlet: str, data: Assignment) -> Staff:
    manager = require(db, actor, outlet, "manager", area="staff")
    if data.account == actor or not now() < data.expires <= manager.expires:
        raise HTTPException(403)
    bounds.validate(db, outlet, data.scope, data.expires)
    selected = [data.role, *data.additional]
    if len(set(selected)) != len(selected) or not set(selected) <= set(
        permissions.ASSIGNABLE
    ):
        raise HTTPException(422)
    if (
        data.scope != Scope()
        or data.additional
        or data.role not in permissions.LEGACY
        or (
            data.role in permissions.DEFAULTS
            and db.scalar(
                select(Policy.id)
                .where(
                    Policy.outlet == outlet,
                    Policy.key == permissions.PREFIX + data.role,
                    Policy.approved_by.is_not(None),
                )
                .limit(1)
            )
        )
    ):
        permissions.admin(db, actor, outlet)
    active_account(db, data.account)
    values = {
        "id": uuid4(),
        "outlet": outlet,
        "role": data.role,
        "assigned": selected,
        "boundaries": {"scope": data.scope.model_dump(mode="json")},
        "account": data.account,
        "expires": data.expires,
        "revoked": False,
    }
    query = (
        insert(Grant)
        .values(**values)
        .on_conflict_do_update(
            index_elements=[Grant.account, Grant.outlet],
            set_=values,
            where=(Grant.revoked | (Grant.expires <= now()))
            & (Grant.role.not_in(["manager", *permissions.ADMINS])),
        )
        .returning(Grant)
    )
    grant = db.scalar(query)
    if not grant:
        raise HTTPException(409)
    for role in selected:
        record(db, actor, "grant." + role, data.account, outlet, data.reason)
    return staff(db, grant)


def revoke(db: Session, actor: UUID, outlet: str, grant_id: UUID, reason: str) -> None:
    require(db, actor, outlet, "manager", area="staff")
    grant = db.scalar(
        select(Grant)
        .where(Grant.id == grant_id, Grant.outlet == outlet)
        .with_for_update()
    )
    if not grant or grant.revoked:
        raise HTTPException(404)
    if grant.role in ("manager", *permissions.ADMINS):
        raise HTTPException(403)
    if grant.role not in permissions.LEGACY or len(grant.assigned) > 1:
        permissions.admin(db, actor, outlet)
    grant.revoked = True
    record(db, actor, "grant.revoked", grant.account, outlet, reason)


def team(db: Session, actor: UUID, outlet: str) -> list[Staff]:
    require(db, actor, outlet, "manager", area="staff")
    return [
        staff(db, g)
        for g in db.scalars(
            select(Grant).where(
                Grant.outlet == outlet, ~Grant.revoked, Grant.expires > now()
            )
        )
    ]


def draft(db: Session, actor: UUID, outlet: str, key: str, data: Draft) -> Revision:
    require(db, actor, outlet, "editor", "manager", area="policies")
    previous = latest(db, outlet, key)
    if (previous.version if previous else 0) != data.version:
        raise HTTPException(409)
    query = (
        insert(Policy)
        .values(
            outlet=outlet,
            key=key,
            author=actor,
            content=data.content,
            version=data.version + 1,
        )
        .on_conflict_do_nothing()
        .returning(Policy)
    )
    revision = db.scalar(query)
    if not revision:
        raise HTTPException(409)
    record(db, actor, "policy.drafted", revision.id, outlet, data.reason)
    return Revision.model_validate(revision)


def pending(db: Session, outlet: str, key: str, revision: UUID) -> Policy:
    row = latest(db, outlet, key)
    if not row or row.id != revision or row.approved_by:
        raise HTTPException(409)
    return row


def delegate(
    db: Session, actor: UUID, outlet: str, key: str, revision: UUID, data: Delegation
) -> Revision:
    manager = require(db, actor, outlet, "manager", area="policies")
    reviewer = require(db, data.reviewer, outlet, "reviewer", area="policies")
    active_account(db, data.reviewer)
    row = pending(db, outlet, key, revision)
    if row.author == data.reviewer or not now() < data.deadline <= min(
        manager.expires, reviewer.expires
    ):
        raise HTTPException(403)
    if row.reviewer and row.deadline and row.deadline > now():
        raise HTTPException(409)
    row.reviewer = data.reviewer
    row.reviewer_grant = reviewer.id
    row.deadline = data.deadline
    record(db, actor, "policy.delegated", row.id, outlet, data.reason)
    return Revision.model_validate(row)


def approve(
    db: Session, actor: UUID, outlet: str, key: str, revision: UUID, reason: str
) -> Revision:
    grant = require(db, actor, outlet, "manager", "reviewer", area="policies")
    row = pending(db, outlet, key, revision)
    if actor == row.author or (
        row.reviewer
        and (
            actor != row.reviewer
            or grant.id != row.reviewer_grant
            or not row.deadline
            or row.deadline <= now()
        )
    ):
        raise HTTPException(403)
    row.approved_by = actor
    record(db, actor, "policy.approved", row.id, outlet, reason)
    return Revision.model_validate(row)


def history(db: Session, actor: UUID, outlet: str, key: str) -> list[Revision]:
    require(db, actor, outlet, "editor", "manager", "reviewer", area="policies")
    return [
        Revision.model_validate(r)
        for r in db.scalars(
            select(Policy)
            .where(Policy.outlet == outlet, Policy.key == key)
            .order_by(desc(Policy.version))
        )
    ]


def events(db: Session, actor: UUID, outlet: str) -> list[Event]:
    require(db, actor, outlet, "manager", area="audit")
    return [
        Event.model_validate(e)
        for e in db.scalars(
            select(Audit)
            .where(Audit.outlet == outlet)
            .order_by(desc(Audit.at))
            .limit(100)
        )
    ]
