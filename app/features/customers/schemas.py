from typing import Annotated
from uuid import UUID

from pydantic import Field, StringConstraints

from app.features.catalog.schemas import Slug
from app.features.governance.schemas import Key
from app.features.identity.schemas import Input, Name
from app.features.inventory.schemas import Code


class Details(Input):
    recipient: Name
    phone: str = Field(pattern=r"^\+?[0-9]{9,15}$")
    address: Annotated[
        str,
        StringConstraints(
            strip_whitespace=True,
            min_length=5,
            max_length=320,
            pattern=r"^[^\x00-\x1f]+$",
        ),
    ]


class NewAddress(Details):
    key: UUID


class EditAddress(Details):
    version: int = Field(ge=1)


class AddressView(EditAddress, from_attributes=True):
    id: UUID


class Bookmark(Input):
    outlet: Key
    slug: Slug
    sku: Code
    saved: bool
