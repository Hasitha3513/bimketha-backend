from datetime import date
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel


class Line(BaseModel):
    entry: UUID
    source: UUID
    original: UUID | None
    amount: Decimal
    revision: int
    agreement_version: int
    rate: Decimal
    threshold: Decimal | None
    upper_rate: Decimal | None
    fee: Decimal


class Statement(BaseModel):
    month: date
    due: date
    turnover: Decimal
    amount: Decimal
    lines: list[Line]


class Receipt(BaseModel):
    id: UUID
    posted: date
    kind: str
    amount: Decimal


class Summary(BaseModel):
    receipts: list[Receipt]
    balance: Decimal
    overdue: Decimal
    statements: list[Statement]
