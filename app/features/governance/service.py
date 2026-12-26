from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import desc, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.features.identity.schemas import Membership
from app.features.identity.service import active_account

from .audit import record
from .models import Audit, Grant, Policy
from .repository import latest
from .schemas import Assignment, Delegation, Draft, Event, Revision, Staff


def now() -> datetime:
    return datetime.now(UTC)


def memberships(db: Session, account: UUID) -> list[Membership]:
    rows = db.scalars(
        select(Grant)
        .where(Grant.account == account, ~Grant.revoked, Grant.expires > now())
        .order_by(Grant.outlet)
    )
    return [Membership.model_validate(g, from_attributes=True) for g in rows]


def require(db: Session, actor: UUID, outlet: str, *roles: str) -> Grant:
    grant = db.scalar(
        select(Grant)
        .where(Grant.account == actor, Grant.outlet == outlet)
        .with_for_update()
    )
    if not grant or grant.revoked or grant.expires <= now() or grant.role not in roles:
        raise HTTPException(403)
    return grant


def staff(db: Session, g: Grant) -> Staff:
    account = active_account(db, g.account)
    return Staff(
        id=g.id, account=g.account, name=account.name, role=g.role, expires=g.expires
    )


def assign(db: Session, actor: UUID, outlet: str, data: Assignment) -> Staff:
    manager = require(db, actor, outlet, "manager")
    if data.account == actor or not now() < data.expires <= manager.expires:
        raise HTTPException(403)
    active_account(db, data.account)
    values = {
        "id": uuid4(),
        "outlet": outlet,
        "role": data.role,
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
            & (Grant.role != "manager"),
        )
        .returning(Grant)
    )
    grant = db.scalar(query)
    if not grant:
        raise HTTPException(409)
    record(db, actor, "grant." + data.role, data.account, outlet, data.reason)
    return staff(db, grant)


def revoke(db: Session, actor: UUID, outlet: str, grant_id: UUID, reason: str) -> None:
    require(db, actor, outlet, "manager")
    grant = db.scalar(
        select(Grant)
        .where(Grant.id == grant_id, Grant.outlet == outlet)
        .with_for_update()
    )
    if not grant or grant.revoked:
        raise HTTPException(404)
    if grant.role == "manager":
        raise HTTPException(403)
    grant.revoked = True
    record(db, actor, "grant.revoked", grant.account, outlet, reason)


def team(db: Session, actor: UUID, outlet: str) -> list[Staff]:
    require(db, actor, outlet, "manager")
    return [
        staff(db, g)
        for g in db.scalars(
            select(Grant).where(
                Grant.outlet == outlet, ~Grant.revoked, Grant.expires > now()
            )
        )
    ]


def draft(db: Session, actor: UUID, outlet: str, key: str, data: Draft) -> Revision:
    require(db, actor, outlet, "editor", "manager")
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
    manager = require(db, actor, outlet, "manager")
    reviewer = require(db, data.reviewer, outlet, "reviewer")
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
    grant = require(db, actor, outlet, "manager", "reviewer")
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
    require(db, actor, outlet, "editor", "manager", "reviewer")
    return [
        Revision.model_validate(r)
        for r in db.scalars(
            select(Policy)
            .where(Policy.outlet == outlet, Policy.key == key)
            .order_by(desc(Policy.version))
        )
    ]


def events(db: Session, actor: UUID, outlet: str) -> list[Event]:
    require(db, actor, outlet, "manager")
    return [
        Event.model_validate(e)
        for e in db.scalars(
            select(Audit)
            .where(Audit.outlet == outlet)
            .order_by(desc(Audit.at))
            .limit(100)
        )
    ]
