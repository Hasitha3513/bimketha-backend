from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.features.governance.schemas import Reason
from app.features.identity.schemas import Input


class Intent(Input):
    order_id: UUID
    key: UUID
    method: Literal["sandbox", "cash", "transfer"]
    reference: str | None = Field(default=None, pattern="^[A-Z0-9][A-Z0-9-]{3,63}$")

    @model_validator(mode="after")
    def validate_reference(self) -> Self:
        if (self.method == "transfer") != (self.reference is not None):
            raise ValueError("Only transfers require a reference")
        return self


class ProviderEvent(Input):
    id: UUID
    payment_id: UUID
    order_id: UUID
    currency: str = Field(pattern="^[A-Z]{3}$")
    amount: Decimal = Field(gt=0, decimal_places=2, max_digits=20)
    outcome: Literal["success", "failed"]


class Receipt(BaseModel):
    result: str


class RefundRequest(Reason):
    key: UUID


class Review(Reason):
    action: Literal[
        "approve", "reject", "post", "approve_refund", "reject_refund", "post_refund"
    ]
    refund_id: UUID | None = None


class RefundView(BaseModel, from_attributes=True):
    id: UUID
    reason: str
    state: str


class PaymentView(BaseModel, from_attributes=True):
    id: UUID
    order_id: UUID
    method: str
    reference: str | None
    amount: Decimal
    state: str
    refund: RefundView | None = None
    sandbox: Literal[True] = True


class EventView(ProviderEvent):
    received: datetime
    result: str
