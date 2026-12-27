from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints

from app.features.identity.schemas import Input, Name

Key = Annotated[str, StringConstraints(pattern="^[a-zA-Z0-9_-]{1,64}$")]


class Reason(Input):
    reason: Name


class Assignment(Reason):
    account: UUID
    role: Literal["cashier", "reviewer", "editor", "warehouse", "driver"]
    expires: AwareDatetime


class Staff(BaseModel):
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
