from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy.orm import Session

from .models import Audit


def record(
    db: Session,
    actor: UUID,
    action: str,
    target: UUID,
    outlet: str | None = None,
    reason: str = "",
) -> None:
    db.add(
        Audit(
            actor=actor,
            action=action,
            target=target,
            outlet=outlet,
            reason=reason,
            at=datetime.now(UTC),
        )
    )
