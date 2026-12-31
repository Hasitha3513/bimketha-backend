from datetime import date, datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class SaleLine(BaseModel):
    entry: UUID
    channel: str
    date_local: date
    original: Decimal
    returned: Decimal
    net: Decimal
    status: str


class Month(BaseModel):
    lines: list[SaleLine]
    month: date
    due: date
    revision: int
    threshold: Decimal
    award: Decimal
    sales: Decimal
    cleared: Decimal
    held: int
    clears: datetime
    closed: bool
    posted: Decimal
    adjustment: Decimal
    overdue: bool
    entry: UUID | None
