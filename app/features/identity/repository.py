from datetime import datetime, timedelta

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .models import Challenge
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
