from datetime import datetime
from decimal import Decimal
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.governance.payout import Rules
from app.features.inventory.schemas import Code, Command


class Payee(Command):
    action: Literal["verify_payee", "revoke_payee"]
    target: UUID
    reference: Code | None = None


class Control(Command):
    action: Literal[
        "hold", "review_hold", "release_hold", "review_reversal", "finance_check"
    ]
    target: UUID


class Transfer(Command):
    action: Literal["record_transfer"]
    target: UUID
    reference: Code


class Earning(BaseModel):
    entry: UUID
    source: UUID
    amount: Decimal
    remaining: Decimal
    clears: datetime
    status: str
    held: bool
    review_due: datetime | None
    reversal_review: bool


class Balance(BaseModel):
    rules: Rules
    version: int
    owner: UUID
    verified: bool
    weekly_paid: Decimal
    reserved: Decimal
    available: Decimal
    requestable: Decimal
    earnings: list[Earning]
    credits: Decimal
    adjustment_pending: bool


class Request(BaseModel):
    id: UUID
    amount: Decimal
    state: str
    checked_by: UUID | None
    reviewer: UUID | None
    current: bool


class Account(BaseModel):
    balance: Balance
    payee: str | None
    requests: list[Request]


class History(BaseModel):
    actor: UUID
    owner: UUID
    target: UUID
    action: str
    reason: str
    reference: str | None
    created: datetime


class Desk(BaseModel):
    actor: UUID
    finance: bool
    manager: bool
    active: bool
    accounts: list[Account] = Field(default_factory=list)
    history: list[History] = Field(default_factory=list)
