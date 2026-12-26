from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool, model_validator

from app.features.governance.schemas import Key, Reason
from app.features.identity.schemas import Name
from app.features.inventory.schemas import PickLot
from app.features.orders.schemas import QuoteView


class Configure(Reason):
    key: UUID
    kind: Literal["site", "courier", "link"]
    code: Key
    name: Name
    rate: Decimal = Field(ge=0, max_digits=14, decimal_places=2, default=Decimal(0))
    version: int = Field(ge=0)
    enabled: StrictBool


class DeliveryOption(BaseModel, from_attributes=True):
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


class Fulfill(ReturnRequest):
    action: Literal[
        "assign",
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
        for field, required in [
            (self.courier, self.action == "assign"),
            (self.tracking, self.action == "assign"),
            (self.proof, self.action in ("deliver", "collect", "receive")),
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
    desk: str | None
    site: DeliveryOption | None
    tracking: str | None
    events: list[Milestone]


class Evidence(Milestone):
    actor: UUID
    reason: str
    proof: str | None
    version: int


class DispatchView(Progress):
    lots: list[PickLot]
    desk: str | None
    site: DeliveryOption | None
    courier: DeliveryOption | None
    tracking: str | None
    restock: bool | None
    events: list[Evidence]
    quote: QuoteView
