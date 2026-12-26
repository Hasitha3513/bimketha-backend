from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.features.catalog.schemas import Slug
from app.features.governance.schemas import Key, Reason

Code = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, to_upper=True, pattern=r"^[a-zA-Z0-9_-]{1,64}$"
    ),
]
Qty = Annotated[int, Field(gt=0, le=100000000, strict=True)]
Nonnegative = Annotated[int, Field(ge=0, le=100000000, strict=True)]
Money = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


class Command(Reason):
    key: UUID


class Result(BaseModel):
    id: UUID
    state: str


class Reserve(Command):
    action: Literal["reserve"]
    slug: Slug
    sku: Code
    units: Qty
    minutes: int = Field(default=15, ge=1, le=1440)


class ReservationDecision(Command):
    action: Literal["consume", "cancel_reservation"]
    group: UUID


class Transfer(Command):
    action: Literal["transfer"]
    batch: UUID
    destination: Key
    units: Qty
    quote: Money


class Count(Command):
    action: Literal["count"]
    batch: UUID
    version: Nonnegative
    counted: Nonnegative


class Damage(Command):
    action: Literal["damage"]
    batch: UUID
    units: Qty


class Decision(Command):
    action: Literal[
        "accept",
        "dispatch",
        "receive_transfer",
        "cancel_transfer",
        "approve_count",
        "reject_count",
        "return_damage",
        "receive_damage",
        "release_damage",
        "discard_damage",
    ]
    allocation: UUID


StockCommand = Annotated[
    Reserve | ReservationDecision | Transfer | Count | Damage | Decision,
    Field(discriminator="action"),
]


class AllocationView(BaseModel, from_attributes=True):
    id: UUID
    outlet: str
    batch: UUID
    units: int
    kind: str
    state: str
    destination: str | None
    quote: Decimal | None
    owner: UUID
    version: int | None
    counted: int | None
    expires: datetime | None
    group_id: UUID | None


class Entry(BaseModel, from_attributes=True):
    id: UUID
    actor: UUID
    action: str
    batch: UUID
    delta: int
    reserved_delta: int
    balance: int
    reserved: int
    reference: UUID
    at: datetime


class StockLine(BaseModel):
    batch: UUID
    product: UUID
    code: str
    expiry: date
    size_g: int
    recalled: bool
    held: bool
    sku: str
    units: int
    reserved: int
    available: int
    version: int
    blocked: bool


class InventoryView(BaseModel):
    stock: list[StockLine]
    allocations: list[AllocationView]
    movements: list[Entry]


class PickLot(BaseModel):
    code: str
    sku: str
    units: int
    state: str
