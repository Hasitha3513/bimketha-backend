from datetime import datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from .schemas import Input, Label, ProductDraft, Slug, State


class ImportFile(Input):
    csv_text: str = Field(min_length=1, max_length=100000, pattern=r"^[^\x00]+$")


class ImportDraft(ProductDraft):
    pass


class ImportRow(BaseModel):
    line: int
    slug: Slug
    draft: ImportDraft
    category_version: int


class ImportPreview(BaseModel):
    rows: list[ImportRow]
    errors: list[str]


class ImportCommand(Input):
    action: Literal["submit", "approve", "reject", "apply", "withdraw"]
    key: UUID
    reason: Label
    version: int = Field(ge=0)
    batch: UUID | None = None
    source: ImportFile | None = None

    @model_validator(mode="after")
    def shape(self) -> Self:
        if self.action == "submit":
            if self.batch or not self.source or self.version:
                raise ValueError("Submit a new file at version zero")
        elif not self.batch or self.source or not self.version:
            raise ValueError("Target a saved batch and version")
        return self


class ImportStep(BaseModel, from_attributes=True):
    batch: UUID
    version: int
    actor: UUID
    action: str
    reason: str
    at: datetime


class ImportBatch(BaseModel):
    history: list[ImportStep]
    rows: list[ImportRow]
    drafts: list[State]


class ImportDesk(BaseModel):
    actor: UUID
    role: str
    columns: list[str]
    batches: list[ImportStep]
