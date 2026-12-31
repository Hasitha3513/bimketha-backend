from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, model_validator

from app.features.governance.delivery import Route
from app.features.governance.schemas import Key, Reason
from app.features.identity.schemas import Name
from app.features.inventory.schemas import PickLot
from app.features.orders.schemas import QuoteView


class Configure(Reason):
    capacity: int | None = Field(default=None, ge=1, le=100000, strict=True)
    location: Name | None = None
    key: UUID
    kind: Literal["site", "courier", "link", "zone"]
    code: Key
    name: Name
    rate: Decimal = Field(ge=0, max_digits=14, decimal_places=2, default=Decimal(0))
    version: int = Field(ge=0)
    enabled: StrictBool


class DeliveryOption(BaseModel, from_attributes=True):
    tariff: Route | None = None
    capacity: int | None = None
    location: str | None = None
    id: UUID
    outlet: str
    kind: str
    code: str
    name: str
    rate: Decimal
    version: int
    enabled: bool


class ReturnRequest(Reason):
    key: UUID
    version: int = Field(ge=0)


class CustomerRequest(ReturnRequest):
    kind: Literal["standard", "damage", "wrong", "quality", "cancel"] = "standard"
    evidence: Name | None = None


class PickupPass(ReturnRequest):
    delegate: Name | None = None


class IssuedPass(BaseModel):
    code: str
    version: int
    deadline: datetime


class PickupView(BaseModel):
    revision: int
    deadline: datetime | None
    expired: bool
    delegates: bool
    delegated: bool
    issued: bool
    custodian: str
    hours: int


class Fulfill(ReturnRequest):
    pickup_code: str | None = Field(default=None, pattern="^[0-9a-f]{16}$")
    delegate: Name | None = None
    sealed: StrictBool = False
    reference: Name | None = None
    driver: UUID | None = None
    cash: Decimal | None = Field(default=None, gt=0, decimal_places=2, max_digits=20)
    shift: UUID | None = None
    action: Literal[
        "assign",
        "settle_cod",
        "uncollected",
        "send_pickup",
        "accept_pickup",
        "return_pickup",
        "pickup_damage",
        "pickup_missing",
        "resolve_pickup",
        "pick",
        "unpick",
        "pack",
        "dispatch",
        "checkpoint",
        "deliver",
        "collect",
        "fail",
        "retry",
        "authorize",
        "reject",
        "receive",
        "inspect",
        "approve",
        "post",
    ]
    courier: Key | None = None
    tracking: Name | None = None
    proof: Name | None = None
    restock: StrictBool | None = None

    @model_validator(mode="after")
    def evidence(self) -> Self:
        if (
            ((self.pickup_code or self.delegate) and self.action != "collect")
            or (self.driver and self.action != "assign")
            or (
                self.cash is not None
                and self.action not in ("collect", "deliver", "settle_cod")
            )
            or (self.shift and self.action not in ("post", "settle_cod"))
        ):
            raise ValueError("Unexpected settlement or assignment")
        for field, required in [
            (self.courier, self.action == "assign"),
            (self.tracking, self.action == "assign"),
            (
                self.proof,
                self.action
                in (
                    "deliver",
                    "collect",
                    "receive",
                    "uncollected",
                    "send_pickup",
                    "accept_pickup",
                    "return_pickup",
                    "pickup_damage",
                    "pickup_missing",
                    "resolve_pickup",
                ),
            ),
            (self.restock, self.action == "inspect"),
        ]:
            if (field is not None) != required:
                raise ValueError("Incorrect evidence for action")
        return self


class Progress(BaseModel, from_attributes=True):
    order_id: UUID
    version: int
    stage: str


class Milestone(BaseModel, from_attributes=True):
    action: str
    at: datetime
    stage: str


class Tracking(Progress):
    pickup: PickupView | None = None
    desk: str | None
    site: DeliveryOption | None
    tracking: str | None
    events: list[Milestone]


class Evidence(Milestone):
    kind: str | None = None
    reference: str | None = None
    actor: UUID
    reason: str
    proof: str | None
    version: int


class DispatchView(Progress):
    pickup: PickupView | None = None
    driver: UUID | None = None
    cod: bool = False
    collector: UUID | None = None
    settlement: UUID | None = None
    lots: list[PickLot]
    desk: str | None
    site: DeliveryOption | None
    courier: DeliveryOption | None
    tracking: str | None
    restock: bool | None
    events: list[Evidence]
    quote: QuoteView


class ZoneChoices(BaseModel):
    configured: bool
    choices: list[DeliveryOption]
