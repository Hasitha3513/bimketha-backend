"""Provision a protected outlet position for a verified account."""

import argparse
from datetime import UTC, datetime
from uuid import UUID, uuid4

from pydantic import AwareDatetime, TypeAdapter
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.db.database import build_engine
from app.features.identity.service import active_account

from .audit import record
from .models import Grant
from .schemas import Key


def provision(
    db: Session, account: UUID, outlet: str, expires: datetime, role: str = "manager"
) -> None:
    if role not in ("manager", "business_owner", "super_admin"):
        raise ValueError("Invalid bootstrap role")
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
        existing.role = role
        existing.assigned = [role]
        existing.boundaries = {}
        existing.expires = expires
        existing.revoked = False
        existing.id = uuid4()
    else:
        db.add(
            Grant(
                account=account,
                outlet=outlet,
                role=role,
                expires=expires,
                assigned=[role],
            )
        )
    record(db, account, role + ".provisioned", account, outlet, "Operator CLI")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("account", type=UUID)
    parser.add_argument("outlet", type=TypeAdapter(Key).validate_python)
    parser.add_argument("expires", type=TypeAdapter(AwareDatetime).validate_python)
    parser.add_argument(
        "--role",
        choices=["manager", "business_owner", "super_admin"],
        default="manager",
    )
    args = parser.parse_args()
    with Session(build_engine(Settings())) as session, session.begin():
        provision(session, args.account, args.outlet, args.expires, args.role)
