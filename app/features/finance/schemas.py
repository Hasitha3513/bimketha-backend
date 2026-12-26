from datetime import datetime
from decimal import Decimal
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.identity.schemas import Input
from app.features.orders.schemas import QuoteView


class InvoiceView(BaseModel, from_attributes=True):
    id: UUID
    payment_id: UUID
    order_id: UUID
    issued: datetime
    snapshot: QuoteView


class CashCount(Input):
    key: UUID
    counted: Decimal = Field(ge=0, max_digits=20, decimal_places=2)


class CountView(BaseModel, from_attributes=True):
    id: UUID
    expected: Decimal
    counted: Decimal
    created: datetime


class CaseView(BaseModel, from_attributes=True):
    id: UUID
    kind: str
    reference: UUID
    created: datetime
    resolved: datetime | None
    note: str | None


class Posting(BaseModel, from_attributes=True):
    id: UUID
    payment_id: UUID
    kind: str
    debit: str
    credit: str
    amount: Decimal
    reversal_of: UUID | None
    posted: datetime


class Books(BaseModel):
    cash: Decimal
    journals: list[Posting]
    cases: list[CaseView]
    counts: list[CountView]


class TillPosting(BaseModel, from_attributes=True):
    id: UUID
    receipt: UUID
    shift: UUID
    kind: str
    tender: str
    debit: str
    credit: str
    amount: Decimal
    reversal_of: UUID | None
    posted: datetime
