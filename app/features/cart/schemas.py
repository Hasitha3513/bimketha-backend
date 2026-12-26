from uuid import UUID

from pydantic import BaseModel, Field

from app.features.catalog.schemas import Slug
from app.features.governance.schemas import Key
from app.features.identity.schemas import Input
from app.features.inventory.schemas import Code


class Item(Input):
    slug: Slug
    sku: Code
    units: int = Field(strict=True, ge=1, le=999)


class SetLine(Input):
    outlet: Key
    version: int = Field(ge=0)
    slug: Slug
    sku: Code
    units: int = Field(strict=True, ge=0, le=999)


class Guest(Input):
    outlet: Key
    key: UUID
    items: list[Item] = Field(min_length=1, max_length=50)


class CartView(BaseModel, from_attributes=True):
    outlet: str
    version: int
    items: list[Item]
