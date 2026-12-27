import secrets
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.features.governance.audit import record

from . import delivery
from .models import Account, BrowserSession, Challenge, LinkChallenge
from .repository import reserve_challenge
from .schemas import Edit, Start, Verify

TTL = timedelta(hours=8)


def digest(value: str) -> str:
    return sha256(value.encode()).hexdigest()


def issue(db: Session, settings: Settings, data: Start) -> None:
    email = data.email.lower()
    now = datetime.now(UTC)
    code = secrets.token_urlsafe(18)
    if not reserve_challenge(db, data, email, now, digest(code)):
        raise HTTPException(429)
    # Uniform delivery prevents disclosing account membership to callers.
    delivery.send(settings, email, data.purpose, code)


def verify(db: Session, data: Verify, device: str = "Browser") -> tuple[Account, str]:
    email = data.email.lower()
    challenge = db.get(Challenge, email, with_for_update=True)
    if (
        not challenge
        or challenge.consumed
        or challenge.issued + timedelta(minutes=10) <= datetime.now(UTC)
        or not secrets.compare_digest(challenge.digest, digest(data.code))
    ):
        raise HTTPException(401)
    user = db.scalar(select(Account).where(Account.email == email).with_for_update())
    if challenge.purpose == "register":
        if user:
            raise HTTPException(409)
        user = Account(email=email, name=challenge.name)
        db.add(user)
        db.flush()
    if not user or not user.active:
        raise HTTPException(401)
    if challenge.purpose == "recover":
        db.execute(delete(LinkChallenge).where(LinkChallenge.account == user.id))
        db.execute(delete(BrowserSession).where(BrowserSession.account == user.id))
    challenge.consumed = True
    token = secrets.token_urlsafe(32)
    db.add(
        BrowserSession(
            digest=digest(token),
            device=device,
            account=user.id,
            expires=datetime.now(UTC) + TTL,
        )
    )
    record(db, user.id, challenge.purpose, user.id)
    return user, token


def authenticate(db: Session, token: str) -> Account:
    user = db.scalar(
        select(Account)
        .join(BrowserSession)
        .where(
            BrowserSession.digest == digest(token),
            BrowserSession.expires > datetime.now(UTC),
            Account.active,
        )
        # Serialize profile/session changes without blocking a concurrent review's
        # foreign-key check on this account (PostgreSQL FOR NO KEY UPDATE).
        .with_for_update(key_share=True)
    )
    if not user:
        raise HTTPException(401)
    return user


def logout(db: Session, user: Account, token: str) -> None:
    db.execute(delete(BrowserSession).where(BrowserSession.digest == digest(token)))
    record(db, user.id, "logout", user.id)


def edit(db: Session, user: Account, data: Edit) -> None:
    if user.version != data.version:
        raise HTTPException(409)
    user.name = data.name
    user.version += 1
    record(db, user.id, "profile.updated", user.id)


def active_account(db: Session, account: UUID) -> Account:
    user = db.get(Account, account)
    if not user or not user.active:
        raise HTTPException(404)
    return user
