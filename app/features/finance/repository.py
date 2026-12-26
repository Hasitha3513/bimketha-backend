from decimal import Decimal

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from .models import Journal


def balance(db: Session, outlet: str) -> Decimal:
    value = case(
        (Journal.debit == "cash", Journal.amount),
        (Journal.credit == "cash", -Journal.amount),
        else_=0,
    )
    return Decimal(
        db.scalar(select(func.sum(value)).where(Journal.outlet == outlet)) or 0
    )
