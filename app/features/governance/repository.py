from sqlalchemy import desc, select, text
from sqlalchemy.orm import Session

from .models import Policy


def latest(db: Session, outlet: str, key: str) -> Policy | None:
    # Serialize inserts and decisions even when the next revision does not exist yet.
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:outlet),hashtext(:key))"),
        {"outlet": outlet, "key": key},
    )
    return db.scalar(
        select(Policy)
        .where(Policy.outlet == outlet, Policy.key == key)
        .order_by(desc(Policy.version))
        .limit(1)
        .with_for_update()
    )
