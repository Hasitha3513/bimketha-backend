"""Provision one outlet manager from a previously verified account."""

import argparse
from datetime import UTC, datetime
from uuid import UUID

from pydantic import AwareDatetime, TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.database import build_engine
from app.features.identity.service import active_account

from .audit import record
from .models import Grant
from .schemas import Key


def provision(db: Session, account: UUID, outlet: str, expires: datetime) -> None:
    active_account(db, account)
    if expires <= datetime.now(UTC):
        raise ValueError("Future expiry required")
    existing = db.scalar(
        select(Grant)
        .where(Grant.account == account, Grant.outlet == outlet)
        .with_for_update()
    )
    if existing:
        if not existing.revoked and existing.expires > datetime.now(UTC):
            raise ValueError("An active grant already exists")
        db.delete(existing)
        db.flush()
    db.add(Grant(account=account, outlet=outlet, role="manager", expires=expires))
    record(db, account, "manager.provisioned", account, outlet, "Operator CLI")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("account", type=UUID)
    parser.add_argument("outlet", type=TypeAdapter(Key).validate_python)
    parser.add_argument("expires", type=TypeAdapter(AwareDatetime).validate_python)
    args = parser.parse_args()
    with Session(build_engine(Settings())) as session, session.begin():
        provision(session, args.account, args.outlet, args.expires)
