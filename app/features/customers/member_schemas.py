from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field

from app.features.catalog.schemas import Slug
from app.features.identity.schemas import Input, Name

Amount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Instrument = Literal["wallet", "voucher", "gift_card"]


class Action(Input):
    key: UUID


class Apply(Action):
    action: Literal["apply"]
    role: Literal["agent", "referrer", "franchise", "trade"]
    note: Name


class Issue(Action):
    action: Literal["issue"]
    owner: UUID
    kind: Instrument
    amount: Amount
    expires: AwareDatetime
    reason: Name


class MemberDecision(Action):
    action: Literal["approve", "reject", "post", "refund"]
    target: UUID
    reason: Name


class Spend(Action):
    action: Literal["spend"]
    target: UUID
    amount: Amount
    version: int = Field(ge=0)


MemberCommand = Annotated[
    Apply | Issue | MemberDecision | Spend, Field(discriminator="action")
]


class MemberReceipt(BaseModel, from_attributes=True):
    id: UUID
    action: str


class Movement(BaseModel):
    id: UUID
    action: str
    amount: Decimal
    created: datetime
    target: UUID | None


class InstrumentView(BaseModel):
    id: UUID
    kind: Instrument
    expires: datetime
    balance: Decimal
    expired: Decimal
    version: int
    entries: list[Movement]


class MemberCase(BaseModel):
    id: UUID
    owner: UUID
    action: str
    state: str
    description: str
    mine: bool
    reviewer: bool


class MemberView(BaseModel):
    sandbox: Literal[True] = True
    cases: list[MemberCase]
    instruments: list[InstrumentView]
    totals: dict[str, Decimal]
    points: Decimal
    loyalty: Decimal
    referral: Decimal
    tier: str


class MemberPreferences(Input):
    version: int = Field(ge=0)
    history: bool
    alerts: bool
    offers: bool


class Interest(Input):
    action: Literal["visit", "watch", "unwatch"]
    slug: Slug
    version: int = Field(ge=0)


class InterestsView(MemberPreferences):
    recent: list[str]
    watches: list[str]
    notices: list[str]
    suggestions: list[str]
