from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import BrowserSession, Challenge, IdentityCase, Link
from .schemas import Start


def reserve_challenge(
    db: Session, data: Start, email: str, now: datetime, code_digest: str
) -> bool:
    values = {
        "email": email,
        "issued": now,
        "purpose": data.purpose,
        "name": data.name,
        "digest": code_digest,
        "consumed": False,
    }
    statement = (
        insert(Challenge)
        .values(**values)
        .on_conflict_do_update(
            index_elements=[Challenge.email],
            set_=values,
            where=Challenge.issued <= now - timedelta(minutes=1),
        )
        .returning(Challenge.email)
    )
    return db.scalar(statement) is not None


def linked(db: Session, account: UUID) -> list[Link]:
    return list(db.scalars(select(Link).filter_by(account=account)))


def devices(db: Session, account: UUID) -> list[BrowserSession]:
    return list(
        db.scalars(
            select(BrowserSession)
            .where(
                BrowserSession.account == account,
                BrowserSession.expires > datetime.now(UTC),
            )
            .order_by(BrowserSession.expires.desc())
        )
    )


def cases(db: Session, account: UUID, outlet: str | None) -> list[IdentityCase]:
    scope = IdentityCase.outlet == outlet if outlet else IdentityCase.account == account
    return list(
        db.scalars(
            select(IdentityCase)
            .where(scope)
            .order_by(IdentityCase.created.desc())
            .limit(100)
        )
    )
