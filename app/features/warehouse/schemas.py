from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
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
    id: UUID
    supplier: UUID
    slug: str
    reference: str
    cost: Decimal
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
