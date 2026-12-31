from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, model_validator

from app.features.catalog.schemas import Slug
from app.features.governance.schemas import Key
from app.features.governance.settlement import Rules as SettlementRules
from app.features.identity.schemas import Name
from app.features.inventory.schemas import Code, Command, Money

from .bonus_view import Month as BonusMonth
from .loyalty import Statement as LoyaltyStatement
from .payout_view import Balance as PayoutBalance
from .royalty_view import Summary as RoyaltySummary

Rate = Annotated[Decimal, Field(ge=0, le=100, decimal_places=2)]
Amount = Annotated[Decimal, Field(ge=0, max_digits=14, decimal_places=2)]
Kind = Literal["agent", "referrer", "franchise", "trade"]


class PartnerApplication(Command):
    action: Literal["apply"]
    kind: Kind
    name: Name
    evidence: UUID
    territory: Key
    version: int = Field(ge=0, strict=True)


class Publication(Command):
    action: Literal["store"]
    partner: UUID
    name: Name
    visible: StrictBool
    previous: UUID | None = None


class Prospect(Command):
    action: Literal["lead"]
    territory: Key
    buyer: UUID
    due: date


class FollowUp(Command):
    action: Literal["follow"]
    lead: UUID
    due: date
    stage: Literal["contacted", "qualified", "won", "lost"]


class AgentSample(Command):
    action: Literal["sample"]
    lead: UUID
    slug: Slug
    sku: Code
    units: int = Field(ge=1, le=999, strict=True)


class ReturnSample(Command):
    action: Literal["sample_return"]
    sample: UUID


class SalesBonus(Command):
    action: Literal["bonus"]
    commission: UUID
    amount: Money


class TradeOffer(Command):
    action: Literal["quote"]
    territory: Key
    units: int = Field(ge=1, le=100000, strict=True)
    version: int = Field(ge=1, strict=True)
    expires: date


class Terms(Command):
    application: UUID | None = None
    action: Literal["agreement"]
    owner: UUID
    kind: Kind
    name: Name
    active: StrictBool = True
    version: int = Field(ge=0, strict=True)
    starts: date
    ends: date
    rate: Rate = Decimal(0)
    credit: Amount = Decimal(0)
    days: int = Field(default=0, ge=0, le=365, strict=True)
    slug: Slug | None = None
    sku: Code | None = None
    minimum: int = Field(default=1, ge=1, le=100000, strict=True)
    price: Money | None = None

    @model_validator(mode="after")
    def valid(self) -> Self:
        if self.ends < self.starts:
            raise ValueError("Invalid agreement dates")
        if self.kind == "trade":
            if (
                not (
                    self.slug
                    and self.sku
                    and self.price
                    and (not self.credit or self.days)
                )
                or self.rate
            ):
                raise ValueError("Trade requires pack and credit terms")
        elif (
            self.slug
            or self.sku
            or self.price
            or self.days
            or self.credit
            or self.minimum != 1
            or (self.kind == "referrer" and self.rate)
        ):
            raise ValueError("Unexpected terms")
        return self


class Assist(Command):
    lead: UUID | None = None
    action: Literal["assist"]
    buyer: UUID
    slug: Slug
    sku: Code
    units: int = Field(ge=1, le=999, strict=True)


class Draw(Command):
    action: Literal["withdraw", "redeem"]
    amount: Money


class FranchisePayout(Command):
    action: Literal["settle"]
    owner: UUID


class Statement(Command):
    action: Literal["statement"]
    owner: UUID
    kind: Literal["franchise", "agent"]


class Correction(Command):
    action: Literal["adjust"]
    statement: UUID
    kind: Literal["fee", "credit"]
    amount: Money


class Dispute(Command):
    action: Literal["dispute"]
    statement: UUID
    amount: Money


class Commitment(Command):
    prepaid: StrictBool = False
    quote: UUID | None = None
    action: Literal["commit"]
    units: int = Field(ge=1, le=100000, strict=True)
    version: int = Field(ge=1, strict=True)


class InvoiceRequest(Command):
    action: Literal["invoice", "cancel"]
    commitment: UUID


class Allocate(Command):
    action: Literal["payment"]
    invoice: UUID
    amount: Money


class PartnerDecision(Command):
    action: Literal["approve", "reject", "post"]
    request: UUID


class Preview(Command):
    action: Literal["preview"]
    mode: Literal[
        "royalty", "threshold", "progressive", "inclusive", "exclusive", "exempt"
    ]
    base: Amount
    rate: Rate = Decimal(0)
    threshold: Amount = Decimal(0)
    upper: Rate = Decimal(0)
    bonus: Amount = Decimal(0)
    starts: date
    ends: date
    as_of: date


PartnerCommand = Annotated[
    Terms
    | Assist
    | Draw
    | Statement
    | Correction
    | Dispute
    | Commitment
    | InvoiceRequest
    | Allocate
    | PartnerDecision
    | Preview
    | PartnerApplication
    | Publication
    | Prospect
    | FollowUp
    | AgentSample
    | ReturnSample
    | SalesBonus
    | TradeOffer
    | FranchisePayout,
    Field(discriminator="action"),
]


class PartnerRequest(BaseModel, from_attributes=True):
    id: UUID
    owner: UUID
    maker: UUID
    reviewer: UUID | None
    kind: str
    state: str
    parent: UUID | None
    amount: Decimal
    snapshot: dict[str, Any]
    created: datetime
    posted: datetime | None
    due: date | None


class Storefront(BaseModel):
    code: UUID
    name: str
    outlet: str
    kind: str


class ContractView(BaseModel, from_attributes=True):
    territory: str | None = None
    publication: UUID | None = None
    visible: bool = False
    liability: Decimal | None = None
    id: UUID
    owner: UUID
    kind: str
    active: bool
    version: int
    terms: dict[str, Any]


class Benefit(BaseModel, from_attributes=True):
    id: UUID
    owner: UUID
    kind: str
    amount: Decimal
    source: UUID
    reversal_of: UUID | None
    revision: int
    created: datetime


class Aging(BaseModel):
    bucket: str = "current"
    reminder: str | None = None
    notices: list[str] = Field(default_factory=list)
    invoice: UUID
    due: date
    outstanding: Decimal
    days_overdue: int


class CreditView(BaseModel):
    controlled: bool = False
    blocked: bool = False
    days: int = 0
    partial: bool = True
    review_due: bool = False
    owner: UUID
    limit: Decimal
    committed: Decimal
    outstanding: Decimal
    remaining: Decimal
    aging: list[Aging]


class Settlement(BaseModel):
    statement: UUID
    deadline: datetime | None = None
    unresolved: Decimal = Decimal(0)
    original: Decimal
    adjustment: Decimal
    net: Decimal


class PartnerSale(BaseModel):
    partner: UUID
    order: UUID
    state: str
    total: Decimal
    benefit: Decimal
    created: datetime


class PartnerDesk(BaseModel):
    monthly_bonus: bool = False
    bonus_months: list[BonusMonth] = Field(default_factory=list)
    royalty: RoyaltySummary | None = None
    payout: PayoutBalance | None = None
    cycles: SettlementRules | None = None
    loyalty: LoyaltyStatement | None = None
    sales: list[PartnerSale] = Field(default_factory=list)
    settlements: list[Settlement]
    outlet: str
    sandbox: Literal[True] = True
    agreements: list[ContractView]
    requests: list[PartnerRequest]
    entries: list[Benefit]
    credit: list[CreditView]
    available: Decimal
    pending: Decimal
    points: Decimal
