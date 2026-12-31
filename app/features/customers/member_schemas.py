from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, field_validator

from app.features.catalog.schemas import Slug
from app.features.identity.schemas import Input, Name
from app.features.partners.loyalty import Statement

Amount = Annotated[Decimal, Field(gt=0, max_digits=12, decimal_places=2)]
Instrument = Literal["wallet", "voucher", "gift_card"]


class Action(Input):
    key: UUID


class Birthday(Action):
    action: Literal["birthday"]
    month_day: str | None = Field(pattern=r"^[0-9]{2}-[0-9]{2}$")

    @field_validator("month_day")
    @classmethod
    def valid_day(cls, v: str | None) -> str | None:
        if v:
            datetime.strptime("2000-" + v, "%Y-%m-%d")
        return v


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
    Birthday | Apply | Issue | MemberDecision | Spend, Field(discriminator="action")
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
    programme: Statement
    birthday_month_day: str | None
    birthday_offer: str | None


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
