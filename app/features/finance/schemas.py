from datetime import datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.identity.schemas import Input, Name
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
    exchange: UUID | None = None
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


class BankMatch(Input):
    action: Literal["match"]
    key: UUID
    target: UUID
    reference: Name
    amount: Decimal = Field(ge=0, decimal_places=2, max_digits=20)
    reason: Name


class ProposalInput(Input):
    action: Literal["close", "correct"]
    key: UUID
    target: UUID | None = None
    reason: Name


class FinanceDecision(Input):
    key: UUID
    action: Literal["approve", "reject", "post"]
    target: UUID
    reason: Name


FinanceCommand = Annotated[
    BankMatch | ProposalInput | FinanceDecision, Field(discriminator="action")
]


class FinanceResult(BaseModel, from_attributes=True):
    id: UUID
    action: str
    target: UUID | None
    actor: UUID
    at: datetime
    details: dict[str, Any]


class LedgerRow(BaseModel):
    id: UUID
    source: str
    debit: str
    credit: str
    amount: Decimal
    posted: datetime
    reversal_of: UUID | None = None


class AccountRow(BaseModel):
    name: str
    category: str
    debit: Decimal
    credit: Decimal
    balance: Decimal


class Statements(BaseModel):
    chart: list[AccountRow]
    entries: list[LedgerRow]
    totals: dict[str, Decimal]
    events: list[FinanceResult]
    closed: datetime | None
    invoices: dict[UUID, UUID]
    pending: int
