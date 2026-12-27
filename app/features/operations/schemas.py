from datetime import date
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StrictBool

from app.features.catalog.schemas import Locale, Slug
from app.features.identity.schemas import Input, Name
from app.features.inventory.schemas import Code, Command, Money, Nonnegative, Qty
from app.features.promotions.service import Launch, Rollout, Stop


class Voucher(Command):
    action: Literal["fund", "spend"]
    reference: Code
    amount: Money


class Sample(Command):
    action: Literal["sample"]
    slug: Slug
    sku: Code
    units: Qty


class Spotlight(Command):
    action: Literal["spotlight"]
    slug: Slug
    sku: Code


class Transition(Command):
    action: Literal["approve", "reject", "post", "return", "archive", "dismiss"]
    target: UUID
    version: Qty


class Preferences(Input):
    locale: Locale
    compact: StrictBool


class Save(Command):
    action: Literal["settings"]
    version: Nonnegative
    values: Preferences


class Restore(Command):
    action: Literal["restore"]
    version: Qty
    checkpoint: UUID
    values: Preferences


class Undo(Command):
    action: Literal["undo"]
    version: Qty


class Legacy(Command):
    action: Literal["lead", "document"]
    reference: Code
    name: str = Field(max_length=80)
    due: str = Field(default="", max_length=20)
    link: UUID | None = None


class Correct(Command):
    action: Literal["correct"]
    target: UUID
    version: Qty
    name: Name
    due: date


class MergeLead(Command):
    action: Literal["merge"]
    target: UUID
    version: Qty
    into: UUID
    into_version: Qty


Operation = Annotated[
    Voucher
    | Sample
    | Spotlight
    | Transition
    | Save
    | Restore
    | Undo
    | Legacy
    | Correct
    | MergeLead
    | Launch
    | Stop
    | Rollout,
    Field(discriminator="action"),
]


class OperationView(BaseModel, from_attributes=True):
    id: UUID
    maker: UUID
    reviewer: UUID | None
    kind: str
    reference: str | None
    state: str
    version: int
    amount: Decimal | None
    details: dict[str, Any]


class Desk(BaseModel):
    cases: list[OperationView]
    available: Decimal | None
    redemptions: list[dict[str, str]]
    issues: dict[UUID, str]
    sandbox: Literal[True] = True
