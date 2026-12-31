from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.features.catalog.schemas import Locale
from app.features.customers.schemas import AddressView
from app.features.governance.schemas import Key
from app.features.governance.tax import Breakdown
from app.features.identity.schemas import Input, Name
from app.features.inventory.schemas import Code


class GiftWrap(Input):
    kind: Literal["giftpack", "hamper"]
    box: Literal["Classic", "Kraft", "Midnight"]
    ribbon: Literal["Pine", "Berry", "Gold", "Ocean"]
    card: Literal["Botanical", "Celebration", "Minimal"]
    surprise: bool = False
    recipient: Name
    message: str = Field(default="", max_length=4000, pattern=r"^[^\x00]*$")
    quantity: int = Field(ge=1, le=999, strict=True)


class DeliveryTerms(BaseModel):
    version: int
    grams: int
    shipping: Decimal
    cod_fee: Decimal
    earliest: int
    latest: int
    courier: str | None
    attempts: int
    return_days: int
    damage_hours: int
    evidence: bool
    cancellations: bool
    notify: bool
    wording: str


class Selections(Input):
    cod: bool = Field(default=False, strict=True)
    slot: Name | None = None
    zone: Key | None = None
    gift: GiftWrap | None = None
    ref: UUID | None = None
    assist: UUID | None = None
    collection_site: Key | None = None


class QuotedOptions(BaseModel):
    delivery_terms: DeliveryTerms | None = None
    delivery_fee: Decimal = Decimal("0.00")
    zone_name: str | None = None
    zone_version: int | None = None
    selected: Selections
    packaging: Decimal
    site_name: str | None
    site_version: int | None
    partner_name: str | None
    partner_version: int | None
    availability: list[int]


class RequestQuote(Input):
    selected: Selections | None = None
    coupon: Code | None = None
    outlet: Key
    key: UUID
    version: int = Field(ge=1)
    locale: Locale = "en"
    address_id: UUID | None = None


class Line(BaseModel):
    breakdown: Breakdown | None = None
    coupon_share: Decimal | None = None
    tax: Decimal = Decimal("0.00")
    product: UUID
    revision: UUID
    slug: str
    sku: str
    name: str
    size: int
    unit: str
    units: int
    original: Decimal
    promotion: str | None
    price: Decimal
    subtotal: Decimal


class QuoteView(BaseModel, from_attributes=True):
    options: QuotedOptions | None = None
    coupon: str | None = None
    saving: Decimal | None = None
    id: UUID
    outlet: str
    version: int
    locale: Locale
    address: AddressView | None
    lines: list[Line]
    currency: Literal["LKR"] = "LKR"
    total: Decimal
    expires: datetime
    sandbox: Literal[True] = True


class Checkout(Input):
    assist: UUID | None = None
    ref: UUID | None = None
    collection_site: Key | None = None
    key: UUID
    quote_id: UUID


class Cancel(Input):
    key: UUID
    reason: Name


class CustomerOrderView(BaseModel):
    id: UUID
    quote: QuoteView
    state: Literal["pending", "cancelled", "expired", "paid", "refunded", "cod"]
    created: datetime
    expires: datetime
    closed: datetime | None
    reason: str | None


class OrderNotice(BaseModel, from_attributes=True):
    id: UUID
    order_id: UUID
    state: str
    created: datetime
    delivered: datetime
    read_at: datetime | None


class FailedNotice(BaseModel, from_attributes=True):
    can_retry: bool = False
    id: UUID
    order_id: UUID
    state: str
    created: datetime
    failure: str
    attempts: int
    cycle: int


class RetryNotice(Input):
    key: UUID
    cycle: int = Field(ge=0)
    reason: Name


class RetryReceipt(BaseModel, from_attributes=True):
    event: UUID
    cycle: int
    at: datetime


class MailSettings(Input):
    version: int = Field(ge=0)
    enabled: bool = Field(strict=True)
    locale: Locale


class ChangeMail(MailSettings):
    key: UUID


class MailResult(BaseModel, from_attributes=True):
    number: int
    at: datetime
    outcome: str
    message: str | None


class MailHistory(BaseModel):
    event: UUID
    order_id: UUID
    state: str
    created: datetime
    status: str
    next_attempt: datetime | None
    attempts: list[MailResult]


class MailCopy(Input):
    subject: Name
    body: str = Field(min_length=1, max_length=1200)

    @model_validator(mode="after")
    def tokens(self) -> Self:
        rest = self.body
        for token in ("{order_id}", "{state}"):
            if rest.count(token) != 1:
                raise ValueError("Each order token is required exactly once")
            rest = rest.replace(token, "")
        if any(c in self.subject + rest for c in "{}") or any(
            ord(c) < 32 and c != "\n" for c in self.body
        ):
            raise ValueError("Unsupported token or control character")
        return self


class MailTranslations(Input):
    en: MailCopy
    si: MailCopy
    ta: MailCopy


class MailTrial(Input):
    content: MailTranslations
    locale: Locale
    state: Literal["pending", "paid", "cancelled", "expired", "refunded", "cod"]


class MailPreview(BaseModel):
    subject: str
    body: str


class TemplateCommand(Input):
    key: UUID
    version: int = Field(ge=0)
    reason: Name
    action: Literal["draft", "submit", "approve", "reject", "publish", "withdraw"]
    content: MailTranslations | None = None

    @model_validator(mode="after")
    def draft_only(self) -> Self:
        if (self.action == "draft") != (self.content is not None):
            raise ValueError("Provide content only for drafts")
        return self


class TemplateEntry(BaseModel, from_attributes=True):
    id: UUID
    version: int
    action: str
    actor: UUID
    draft_id: UUID
    content: MailTranslations
    reason: str
    at: datetime


class TemplateDesk(BaseModel):
    actor: UUID
    role: str
    defaults: MailTranslations
    published: TemplateEntry | None
    history: list[TemplateEntry]


class OrderTransition(BaseModel):
    at: datetime
    source: str
    state: str


class Activity(BaseModel):
    id: UUID
    outlet: str
    state: str
    payment: str
    fulfillment: str
    refund: str | None
    total: Decimal
    history: list[OrderTransition]


class ReviewCommand(Input):
    key: UUID
    reason: Name
    context: str = Field(min_length=1, max_length=320)
    version: int = Field(ge=0)
    action: Literal["flag", "acknowledge", "resolve"]


class ReviewNote(BaseModel, from_attributes=True):
    action: str
    actor: UUID
    version: int
    reason: str
    at: datetime


class QueueItem(Activity):
    context: str
    issues: list[str]
    notes: list[ReviewNote]
    review: str
    gift: bool
    units: int
