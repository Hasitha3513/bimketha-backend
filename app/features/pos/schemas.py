from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool

from app.features.cart.schemas import Item
from app.features.finance.schemas import TillPosting
from app.features.governance.loyalty import Public as LoyaltyTerms
from app.features.governance.offline import (
    ApproveOffline,
    OfflinePanel,
    OfflineRules,
    ProposeOffline,
)
from app.features.governance.schemas import Key
from app.features.governance.tax import Terms as TaxTerms
from app.features.identity.schemas import Input, Name
from app.features.inventory.schemas import Command

Money = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2)]
Version = Annotated[int, Field(ge=0, strict=True)]


class Setup(Command):
    referrals: StrictBool | None = None
    action: Literal["configure"]
    device: Key | None = None
    name: Name
    active: StrictBool
    version: Version


class OpenShift(Command):
    action: Literal["open"]
    device: Key
    opening: Money


class Drawer(Command):
    action: Literal["cash_in", "cash_out", "close"]
    shift: UUID
    amount: Money
    version: Version


class RequestReversal(Command):
    sealed: StrictBool = False
    action: Literal["reverse"]
    shift: UUID
    receipt: UUID
    restock: StrictBool


class Estimate(Command):
    action: Literal["partial"]
    receipt: UUID
    returns: list[Item] = Field(min_length=1, max_length=50)
    replacements: list[Item] = Field(min_length=1, max_length=50)


class Exchange(Command):
    action: Literal["exchange"]
    receipt: UUID
    shift: UUID
    returns: list[Item] = Field(min_length=1, max_length=50)
    replacements: list[Item] = Field(max_length=50)
    restock: StrictBool
    sealed: StrictBool = False
    credit: StrictBool = False


class CreditRequest(Input):
    action: Literal["consent", "permit"]
    key: UUID
    review: UUID | None = None
    amount: Money


class CreditLine(BaseModel, from_attributes=True):
    id: UUID
    kind: str
    target: UUID
    amount: Decimal
    at: datetime


class Offer(BaseModel):
    review: UUID
    receipt: UUID
    amount: Decimal
    accepted: bool


class Wallet(BaseModel):
    balance: Decimal
    offers: list[Offer]
    history: list[CreditLine]


class Decide(Command):
    collected: Money = Decimal(0)
    reference: Name | None = None
    action: Literal["approve", "reject", "post"]
    review: UUID


class CloseDay(Command):
    action: Literal["close_day"]
    day: date


class SaleItem(Item):
    price: Money
    revision: UUID | None = None


class Basket(Command):
    action: Literal["hold", "discount"]
    shift: UUID
    items: list[SaleItem] = Field(min_length=1, max_length=50)
    amount: Money = Decimal(0)


class Release(Command):
    action: Literal["resume", "discard"]
    review: UUID


class Lookup(Input):
    shift: UUID
    member: UUID


class TillMemberView(BaseModel):
    name: str
    available: Decimal


class TillLot(BaseModel):
    product: UUID
    sku: str
    code: str
    available: int
    expiry: date
    size_g: int


class RenewOffline(Command):
    action: Literal["renew_offline"]
    shift: UUID


class OfflineWindow(BaseModel):
    shift: UUID
    rules: OfflineRules
    server_time: datetime
    expires: datetime
    used: int
    spent: Decimal


TillCommand = Annotated[
    ProposeOffline
    | ApproveOffline
    | RenewOffline
    | Setup
    | OpenShift
    | Drawer
    | RequestReversal
    | Estimate
    | Exchange
    | Decide
    | CloseDay
    | Basket
    | Release,
    Field(discriminator="action"),
]


class Bill(Input):
    tax_version: Version | None = None
    tax_total: Money | None = None
    loyalty_version: Version | None = None
    credit_permit: UUID | None = None
    method: Literal["card", "qr", "store_credit"] | None = None
    member: UUID | None = None
    redemption: UUID | None = None
    points: Money = Decimal(0)
    discount: UUID | None = None
    saving: Money = Decimal(0)
    agent: UUID | None = None
    buyer: UUID | None = None
    client_id: UUID
    shift: UUID
    device: Key
    outlet_version: Version
    device_version: Version
    items: list[SaleItem] = Field(min_length=1, max_length=50)
    cash: Money
    electronic: Money = Decimal(0)


class SyncBatch(Input):
    outlet: Key
    receipts: list[Bill] = Field(min_length=1, max_length=10)


class SaleView(BaseModel, from_attributes=True):
    method: str | None = None
    saving: Decimal = Decimal(0)
    points: Decimal = Decimal(0)
    agent: UUID | None = None
    estimate: Decimal | None = None
    id: UUID
    client_id: UUID
    shift: UUID
    outlet: str
    device: str
    cashier: UUID
    total: Decimal
    cash: Decimal
    electronic: Decimal
    change: Decimal
    offline: bool
    lines: list[dict[str, Any]]
    at: datetime
    currency: Literal["LKR"] = "LKR"
    sandbox: Literal[True] = True


class SyncResult(BaseModel):
    client_id: UUID
    status: Literal["accepted", "already_processed", "review_required", "rejected"]
    sale: SaleView | None = None
    review: UUID | None = None
    reason: str | None = None


class ShiftView(BaseModel, from_attributes=True):
    id: UUID
    device: str
    cashier: UUID
    day: date
    opening: Decimal
    opened: datetime
    closed: datetime | None
    counted: Decimal | None
    expected: Decimal
    version: int


class RegisterView(BaseModel, from_attributes=True):
    referrals: bool = False
    device: str
    name: str
    active: bool
    version: int


class ReviewView(BaseModel, from_attributes=True):
    id: UUID
    kind: str
    state: str
    actor: UUID
    reviewer: UUID | None
    receipt: UUID | None
    shift: UUID
    reason: str
    payload: dict[str, Any]
    estimate: dict[str, Any] | None


class DailyTotals(BaseModel):
    store_credit: Decimal = Decimal(0)
    day: date
    sales: Decimal
    refunds: Decimal
    net_cash: Decimal
    electronic: Decimal
    counted: Decimal
    expected: Decimal
    variance: Decimal


class TillResult(BaseModel):
    id: UUID
    state: str
    shift: ShiftView | None = None
    setting: RegisterView | None = None
    review: ReviewView | None = None
    report: DailyTotals | None = None


class DrawerEvent(BaseModel):
    shift: UUID
    action: str
    amount: Decimal
    reason: str
    at: datetime


class TillView(BaseModel):
    tax: TaxTerms | None = None
    loyalty: LoyaltyTerms | None = None
    exchanges: bool = False
    store_credit: bool = False
    offline_windows: list[OfflineWindow]
    offline_policies: list[OfflinePanel]
    offline_roles: list[str]

    lots: list[TillLot] = Field(default_factory=list)
    movements: list[DrawerEvent]
    outlet: str
    role: str
    day: date
    registers: list[RegisterView]
    shifts: list[ShiftView]
    receipts: list[SaleView]
    reviews: list[ReviewView]
    postings: list[TillPosting]
    closes: list[DailyTotals]
