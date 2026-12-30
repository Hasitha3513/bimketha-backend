from datetime import datetime
from typing import Annotated
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from app.features.identity.schemas import Input, Name

Key = Annotated[str, StringConstraints(pattern="^[a-zA-Z0-9_-]{1,64}$")]


class Reason(Input):
    reason: Name


class Assignment(Reason):
    account: UUID
    role: Key
    additional: list[Key] = Field(default_factory=list, max_length=20)
    expires: AwareDatetime


class Staff(BaseModel):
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


class RoleChange(Reason):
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
