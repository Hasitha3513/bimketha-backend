import secrets
from datetime import UTC, datetime, timedelta
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.features.governance.audit import record
from app.features.governance.service import require

from . import delivery, repository
from .models import Account, BrowserSession, IdentityCase, Link, LinkChallenge
from .schemas import CaseStart, Contact, Device, IdentityCaseView, IdentityDecision
from .service import digest


def devices(db: Session, user: Account, token: str) -> list[Device]:
    return [
        Device(
            id=s.id,
            device=s.device,
            current=s.digest == digest(token),
            expires=s.expires,
        )
        for s in repository.devices(db, user.id)
    ]


def revoke(db: Session, user: Account, session_id: UUID, token: str) -> None:
    row = db.scalar(select(BrowserSession).filter_by(account=user.id, id=session_id))
    if not row:
        raise HTTPException(404)
    if row.digest == digest(token):
        raise HTTPException(409)
    db.delete(row)
    record(db, user.id, "session.revoked", session_id)


def contacts(db: Session, user: Account) -> list[Contact]:
    return [
        Contact(
            id=r.id,
            kind=r.kind,
            verified=r.verified,
            masked="••••" + r.destination[-4:]
            if r.kind == "mobile"
            else r.destination[0] + "•••@" + r.destination.split("@")[-1],
        )
        for r in repository.linked(db, user.id)
    ]


def begin(db: Session, user: Account, settings: Settings, destination: str) -> None:
    now = datetime.now(UTC)
    dest = destination.lower()
    kind = "email" if "@" in dest else "mobile"
    if dest == user.email or any(
        r.kind == kind for r in repository.linked(db, user.id)
    ):
        raise HTTPException(409)
    # One outstanding proof per account. Serialize resends with authenticated account lock.
    current = db.get(LinkChallenge, user.id)
    if current and current.issued > now - timedelta(minutes=1):
        raise HTTPException(429)
    db.execute(
        delete(LinkChallenge).where(
            (LinkChallenge.account == user.id)
            | (
                (LinkChallenge.destination == dest)
                & (LinkChallenge.issued <= now - timedelta(minutes=5))
            )
        )
    )
    code = f"{secrets.randbelow(10**10):010d}"
    inserted = db.scalar(
        insert(LinkChallenge)
        .values(
            account=user.id,
            destination=dest,
            issued=now,
            attempts=0,
            digest=digest(code),
        )
        .on_conflict_do_nothing()
        .returning(LinkChallenge.account)
    )
    if not inserted:
        raise HTTPException(429)
    if kind == "email":
        delivery.send(settings, dest, "link", code)
    else:
        delivery.sms(settings, dest, code)


def confirm(db: Session, user: Account, code: str) -> bool:
    pending = db.get(LinkChallenge, user.id, with_for_update=True)
    now = datetime.now(UTC)
    if (
        not pending
        or pending.attempts >= 5
        or pending.issued + timedelta(minutes=5) <= now
    ):
        return False
    if not secrets.compare_digest(pending.digest, digest(code)):
        pending.attempts += 1
        return False
    kind = "email" if "@" in pending.destination else "mobile"
    target = db.scalar(
        insert(Link)
        .values(
            account=user.id, kind=kind, destination=pending.destination, verified=now
        )
        .on_conflict_do_nothing()
        .returning(Link.id)
    )
    if not target:
        raise HTTPException(409)
    db.delete(pending)
    record(db, user.id, "identity.linked." + kind, target)
    return True


def unlink(db: Session, user: Account, target: UUID) -> None:
    link = db.scalar(select(Link).filter_by(id=target, account=user.id))
    if not link:
        raise HTTPException(404)
    db.delete(link)
    record(db, user.id, "identity.unlinked", target)


def submit(db: Session, user: Account, data: CaseStart) -> IdentityCaseView:
    row = db.scalar(
        insert(IdentityCase)
        .values(account=user.id, created=datetime.now(UTC), **data.model_dump())
        .on_conflict_do_nothing()
        .returning(IdentityCase)
    )
    if not row:
        raise HTTPException(409)
    record(db, user.id, "identity.requested", row.id, data.outlet)
    return IdentityCaseView.model_validate(row)


def history(
    db: Session, user: Account, outlet: str | None = None
) -> list[IdentityCaseView]:
    if outlet:
        require(db, user.id, outlet, "reviewer", "manager", area="identity")
    return [
        IdentityCaseView.model_validate(r)
        for r in repository.cases(db, user.id, outlet)
    ]


def decide(
    db: Session, user: Account, outlet: str, target: UUID, data: IdentityDecision
) -> IdentityCaseView:
    require(db, user.id, outlet, "reviewer", "manager", area="identity")
    row = db.scalar(
        select(IdentityCase).filter_by(id=target, outlet=outlet).with_for_update()
    )
    if not row:
        raise HTTPException(404)
    if row.account == user.id:
        raise HTTPException(403)
    if row.state != "pending":
        raise HTTPException(409)
    row.reviewer = user.id
    row.state = "approved" if data.decision == "approve" else "rejected"
    record(db, user.id, "identity." + row.state, row.id, outlet, data.reason)
    return IdentityCaseView.model_validate(row)


def confirm_fulfilment(
    db: Session,
    outlet: str,
    target: UUID,
    reference: str,
    actor: UUID,
    reviewer: UUID,
    reason: str,
) -> IdentityCase:
    """Record independent confirmation after an approved privacy request is fulfilled."""
    case = db.get(IdentityCase, target, with_for_update=True)
    if not case or case.outlet != outlet or not case.kind.startswith("privacy-"):
        raise HTTPException(404)
    if actor == reviewer or case.account in (actor, reviewer):
        raise HTTPException(403)
    require(db, actor, outlet, "manager", area="identity")
    require(db, reviewer, outlet, "manager", "reviewer", area="identity")
    if (
        case.state != "approved"
        or not case.reviewer
        or str(case.reference) != reference
    ):
        raise HTTPException(409)
    case.state = "fulfilled"
    record(db, actor, "identity.fulfilled", case.id, outlet, reason)
    return case
