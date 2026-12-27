from datetime import date
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.features.inventory.schemas import Code, Command, Nonnegative, Qty


class PackRun(Command):
    action: Literal["pack"]
    order: UUID
    code: Code
    sku: Code
    units: Qty
    rejects: Nonnegative = 0
    waste: Nonnegative = 0


class BatchDecision(Command):
    action: Literal[
        "review", "release", "reject", "cancel_pack", "hold", "lift_hold", "recall"
    ]
    batch: UUID


PackagingCommand = Annotated[PackRun | BatchDecision, Field(discriminator="action")]


class BatchView(BaseModel, from_attributes=True):
    id: UUID
    source: UUID
    code: str
    sku: str
    size_g: int
    units: int
    rejects: int
    waste: int
    used_g: int
    expiry: date
    state: str
    held: bool
    recalled: bool


class Passport(BaseModel):
    code: str
    source: str
    expiry: date
    size_g: int
    sku: str
    blocked: bool
    recalled: bool


class ScheduleBatch(Command):
    batch: UUID
    worker: UUID
    day: date
    machine: Code
    start_minute: int = Field(strict=True, ge=0, lt=1440)
    end_minute: int = Field(strict=True, gt=0, le=1440)
    version: int = Field(strict=True, ge=0)


class SlotView(BaseModel, from_attributes=True):
    batch: UUID
    worker: UUID
    day: date
    machine: str
    start_minute: int
    end_minute: int
    version: int
