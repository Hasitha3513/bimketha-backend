from datetime import datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.features.identity.schemas import Input, Name

Key = Annotated[str, StringConstraints(pattern="^[a-zA-Z0-9_-]{1,64}$")]


class Reason(Input):
    reason: Name


class Scope(Input):
    start: AwareDatetime | None = None
    end: AwareDatetime | None = None
    device: Key | None = None
    bins: list[Key] = Field(default_factory=list, max_length=100)

    @model_validator(mode="after")
    def validate_window(self) -> Scope:
        if (self.start is None) != (self.end is None) or (
            self.start and self.end and self.start >= self.end
        ):
            raise ValueError("Enter a valid shift interval")
        if len(set(self.bins)) != len(self.bins):
            raise ValueError("Duplicate storage bin")
        return self


class ScopeChange(Reason):
    kind: Literal["scope"]
    scope: Scope
    version: int = Field(ge=0)


class Elevation(Reason):
    kind: Literal["elevation"]
    minutes: int = Field(strict=True, ge=0, le=60)
    version: int = Field(ge=0)


class Assignment(Reason):
    scope: Scope = Field(default_factory=Scope)
    account: UUID
    role: Key
    additional: list[Key] = Field(default_factory=list, max_length=20)
    expires: AwareDatetime


class Staff(BaseModel):
    scope: Scope
    version: int
    sensitive_until: datetime | None
    assigned: list[str]
    id: UUID
    account: UUID
    name: str
    role: str
    expires: datetime


class Draft(Reason):
    version: int = Field(ge=0)
    content: str = Field(min_length=1, max_length=10000, pattern=r"\S")


class Delegation(Reason):
    reviewer: UUID
    deadline: AwareDatetime


class Revision(BaseModel, from_attributes=True):
    id: UUID
    key: str
    version: int
    content: str
    author: UUID
    reviewer: UUID | None
    deadline: datetime | None
    approved_by: UUID | None


class Event(BaseModel, from_attributes=True):
    id: UUID
    actor: UUID
    action: str
    target: UUID
    reason: str
    at: datetime


class Switch(Reason):
    role: Key


LimitKey = Literal[
    "discount", "cancellation", "refund", "purchase", "expense", "stock", "write_off"
]
LimitValue = Annotated[Decimal, Field(ge=0, max_digits=16, decimal_places=2)]
type Limits = dict[LimitKey, LimitValue | None]


class RoleChange(Reason):
    limits: Limits | None = None
    version: int = Field(ge=0)
    permissions: dict[str, str]


class RoleDecision(Reason):
    revision: UUID


class RoleVersion(BaseModel):
    version: int
    author: UUID
    approved_by: UUID
    change: RoleChange


class RoleRow(BaseModel):
    limits: Limits
    default_limits: Limits
    history: list[RoleVersion]
    role: str
    defaults: dict[str, str]
    permissions: dict[str, str]
    version: int
    active: int
    pending: RoleChange | None
    author: UUID | None
    revision: UUID | None


class RolePanel(BaseModel):
    gates: dict[str, str]
    roles: list[RoleRow]
    areas: dict[str, list[str]]
    assignable: list[str]
