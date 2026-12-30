from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.catalog.schemas import Label, Slug
from app.features.inventory.schemas import Code, Command, Money, Qty


class Vendor(Command):
    action: Literal["supplier"]
    name: Label
    contact: Label


class Order(Command):
    action: Literal["order"]
    reference: Code
    supplier: UUID
    slug: Slug
    grams: Qty
    cost: Money


class Bin(Command):
    action: Literal["bin"]
    code: Code
    capacity: Qty


class Receive(Command):
    action: Literal["receive"]
    order: UUID
    code: Code
    bin: Code
    expiry: date


class Inspect(Command):
    action: Literal[
        "approve_receipt", "reject_receipt", "return_supplier", "recall_source"
    ]
    order: UUID


class Pouches(Command):
    action: Literal["materials"]
    pouches: Qty


WarehouseCommand = Annotated[
    Vendor | Order | Bin | Receive | Inspect | Pouches, Field(discriminator="action")
]


class SupplierView(BaseModel, from_attributes=True):
    id: UUID
    name: str
    contact: str


class OrderView(BaseModel, from_attributes=True):
    returned_g: int = 0
    id: UUID
    supplier: UUID
    slug: str
    reference: str
    cost: Decimal | None
    grams: int
    remaining: int
    state: str
    code: str | None
    bin: str | None
    expiry: date | None
    recalled: bool


class BinView(BaseModel, from_attributes=True):
    code: str
    capacity: int


class WarehouseView(BaseModel):
    suppliers: list[SupplierView]
    purchases: list[OrderView]
    bins: list[BinView]
    pouches: int


class Relocate(Command):
    order: UUID
    source_bin: Code
    destination_bin: Code


class SupplierOffer(Command):
    action: Literal["offer"]
    supplier: UUID
    request: Code
    reference: Code
    slug: Slug
    grams: Qty
    cost: Money
    valid_until: date


class Award(Command):
    action: Literal["award"]
    offer: UUID
    reference: Code


class ReturnBulk(Command):
    action: Literal["return_bulk"]
    order: UUID
    grams: Qty


class Labour(Command):
    action: Literal["labour"]
    batch: UUID
    version: Qty
    minutes: Qty
    hourly: Money


class PrintLabel(Command):
    action: Literal["label"]
    batch: UUID
    copies: Qty
    layout: Literal["compact", "standard"]


DeskCommand = Annotated[
    SupplierOffer | Award | ReturnBulk | Labour | PrintLabel,
    Field(discriminator="action"),
]


class SupplyHistory(BaseModel, from_attributes=True):
    id: UUID
    actor: UUID
    target: UUID
    action: str
    at: datetime
    details: dict[str, Any]


class Reconciliation(BaseModel):
    batch: UUID
    receipts: int
    issues: int
    adjustments: int
    closing: int
    matches: bool


class DeskView(BaseModel):
    history: list[SupplyHistory]
    balances: list[Reconciliation]
