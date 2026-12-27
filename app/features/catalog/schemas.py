from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    AwareDatetime,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    model_validator,
)

Slug = Annotated[
    str, StringConstraints(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$", max_length=80)
]
Locale = Literal["en", "si", "ta"]
Label = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=160, pattern=r"^[^\x00-\x1f]+$"
    ),
]
Copy = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=3000, pattern=r"^[^\x00]+$"
    ),
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Names(Input):
    en: Label
    si: Label
    ta: Label


class Description(Input):
    en: Copy
    si: Copy
    ta: Copy


class Change(Input):
    version: int = Field(ge=0)
    reason: Label


class CategoryEdit(Change):
    name: Names
    enabled: bool


class Offer(Input):
    label: Names
    kind: Literal["fixed", "percent"]
    amount: int = Field(gt=0, le=999999999999)
    starts: AwareDatetime
    ends: AwareDatetime
    enabled: bool = True

    def saving(self, price: Decimal) -> Decimal:
        if self.kind == "fixed":
            return Decimal(self.amount)
        return (price * self.amount / 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)


class PackEdit(Input):
    sku: str = Field(pattern="^[A-Z0-9_-]{1,64}$")
    size: int = Field(gt=0, le=10000000)
    unit: Literal["g", "kg", "ml", "l", "item"]
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=0)
    offers: list[Offer] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def check_offers(self) -> Self:
        for offer in self.offers:
            if (
                offer.ends <= offer.starts
                or not 0 < offer.saving(self.price) < self.price
            ):
                raise ValueError("Invalid offer window or discount")
        return self


class ProductDraft(Change):
    category: Slug
    name: Names
    description: Description
    media: list[
        Annotated[
            str,
            StringConstraints(
                pattern=r"^/media/[a-zA-Z0-9_-]+(/[a-zA-Z0-9_-]+)*\.(webp|jpg|jpeg|png|avif)$",
                max_length=240,
            ),
        ]
    ] = Field(min_length=1, max_length=10)
    starts: AwareDatetime | None = None
    ends: AwareDatetime | None = None
    packs: list[PackEdit] = Field(min_length=1, max_length=40)

    @model_validator(mode="after")
    def check_draft(self) -> Self:
        if self.starts and self.ends and self.starts >= self.ends:
            raise ValueError("Invalid publication window")
        if len({p.sku for p in self.packs}) != len(self.packs):
            raise ValueError("Duplicate SKU")
        return self


class State(BaseModel, from_attributes=True):
    id: UUID
    slug: str
    version: int
    draft: UUID
    published: UUID | None


class CategoryState(BaseModel, from_attributes=True):
    slug: str
    version: int
    name: Names
    enabled: bool


class CategoryView(BaseModel):
    slug: str
    name: str


class PackView(BaseModel):
    available: int = 0
    sku: str
    size: int
    unit: str
    original: Decimal
    price: Decimal
    promotion: str | None
    changes_at: datetime | None


class ProductView(BaseModel):
    id: UUID
    slug: str
    revision: UUID
    name: str
    description: str
    category: CategoryView
    media: list[str]
    currency: Literal["LKR"] = "LKR"
    packs: list[PackView]
    ends: datetime | None


class Page(BaseModel):
    items: list[ProductView]
    next_cursor: str | None


class EditView(State):
    category: str
    name: Names
    description: Description
    media: list[str]
    starts: datetime | None
    ends: datetime | None
    packs: list[PackEdit]


class ShelfItem(BaseModel):
    title: Names
    sku: str
    img: str
    size: str
    price: Decimal


class Shelf(BaseModel):
    outlet: str
    currency: Literal["LKR"] = "LKR"
    saved: datetime
    items: list[ShelfItem]
    next_cursor: str | None


class AssetUpload(Input):
    image: str = Field(min_length=4, max_length=1400000)
    reason: Label


class AssetRef(BaseModel):
    path: str


class CatalogAlias(Input):
    slug: Slug
    reason: Label


class RevisionData(ProductDraft):
    pass


class DraftSnapshot(BaseModel):
    revision: UUID
    version: int
    draft: RevisionData
