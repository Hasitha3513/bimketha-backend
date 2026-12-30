from datetime import datetime
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    EmailStr,
    Field,
    StringConstraints,
    model_validator,
)

Name = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00-\x1f]+$"
    ),
]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Start(Input):
    email: EmailStr
    purpose: Literal["register", "login", "recover"]
    name: Name | None = None

    @model_validator(mode="after")
    def check_name(self) -> Self:
        if (self.purpose == "register") != (self.name is not None):
            raise ValueError("Only registration requires a name")
        return self


class Verify(Input):
    email: EmailStr
    code: str = Field(min_length=1, max_length=128, pattern=r"^[a-zA-Z0-9_-]+$")


class Edit(Input):
    name: Name
    version: int = Field(ge=1)


class Membership(BaseModel):
    assigned: list[str]
    access: dict[str, str]
    outlet: str
    role: str
    expires: datetime


class Profile(BaseModel):
    id: UUID
    name: str
    email: str
    version: int
    memberships: list[Membership]


class Device(BaseModel):
    id: UUID
    device: str
    current: bool
    expires: datetime


class LinkStart(Input):
    destination: EmailStr | Annotated[str, Field(pattern=r"^\+[1-9][0-9]{7,14}$")]


class LinkVerify(Input):
    code: str = Field(pattern="^[0-9]{10}$")


class Contact(BaseModel):
    id: UUID
    kind: str
    masked: str
    verified: datetime


class CaseStart(Input):
    outlet: str = Field(pattern="^[a-zA-Z0-9_-]{1,64}$")
    kind: Literal[
        "verification", "privacy-access", "privacy-correction", "privacy-erasure"
    ]
    reference: UUID


class IdentityCaseView(BaseModel, from_attributes=True):
    id: UUID
    account: UUID
    outlet: str
    kind: str
    state: str
    reference: UUID
    created: datetime
    reviewer: UUID | None


class IdentityDecision(Input):
    decision: Literal["approve", "reject"]
    reason: Name
