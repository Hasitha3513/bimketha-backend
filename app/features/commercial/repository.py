from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import CommercialLog


def history(db: Session, outlet: str, decision: str) -> list[CommercialLog]:
    return list(
        db.scalars(
            select(CommercialLog)
            .where(CommercialLog.outlet == outlet, CommercialLog.decision == decision)
            .order_by(CommercialLog.version.desc())
        )
    )
