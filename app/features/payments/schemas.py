from datetime import datetime
from decimal import Decimal
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.features.governance.schemas import Reason
from app.features.identity.schemas import Input, Name


class Intent(Input):
    evidence: str | None = Field(
        default=None, min_length=4, max_length=180, pattern=r"^[^\x00-\x1f]+$"
    )
    receipt_total: Decimal | None = Field(
        default=None, gt=0, max_digits=20, decimal_places=2
    )
    order_id: UUID
    key: UUID
    method: Literal["sandbox", "cash", "transfer", "cod"]
    reference: str | None = Field(default=None, pattern="^[A-Z0-9][A-Z0-9-]{3,63}$")

    @model_validator(mode="after")
    def validate_reference(self) -> Self:
        if (self.method == "transfer") != (self.reference is not None):
            raise ValueError("Only transfers require a reference")
        if self.method == "transfer":
            if (
                not self.evidence
                or len(self.evidence.strip()) < 4
                or self.receipt_total is None
            ):
                raise ValueError("Provide deposit slip evidence and receipt total")
        elif self.evidence is not None or self.receipt_total is not None:
            raise ValueError("Unexpected transfer data")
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
    line: int | None = Field(default=None, ge=0, strict=True)
    units: int | None = Field(default=None, gt=0, le=999, strict=True)

    @model_validator(mode="after")
    def complete_line(self) -> Self:
        if (self.line is None) != (self.units is None):
            raise ValueError("Specify both invoice line and units")
        return self

    key: UUID


class Review(Reason):
    reference: Name | None = None
    action: Literal[
        "approve", "reject", "post", "approve_refund", "reject_refund", "post_refund"
    ]
    refund_id: UUID | None = None


class RefundView(BaseModel, from_attributes=True):
    tax_credit: Decimal | None = None
    line: int | None = None
    units: int | None = None
    amount: Decimal | None = None
    id: UUID
    reason: str
    state: str


class PaymentView(BaseModel, from_attributes=True):
    evidence: str | None = None
    receipt_total: Decimal | None = None
    adjustments: list[RefundView] = Field(default_factory=list)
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
