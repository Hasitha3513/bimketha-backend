from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints

from app.features.governance.schemas import Key
from app.features.identity.schemas import Input, Name
from app.features.inventory.schemas import Command, Money

Text = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, max_length=180, pattern=r"^[^\x00-\x1f]*$"
    ),
]


class WorkspaceField(BaseModel):
    label: str
    kind: str
    required: bool
    options: list[str] | None = None


class EvidenceLookup(Input):
    reference: Key


class WorkspaceSpec(BaseModel):
    readings: tuple[str, ...] | None = None
    assumptions: dict[str, str] | None = None
    terms: list[str] | None = None
    registry: str | None = None
    period: str | None = None
    preview: bool = False
    assistance: str | None = None
    execution_hint: str | None = None
    desk: str = "review"
    reference: str | None = None
    reversal: str | None = None
    code: str
    title: str
    group: str
    task: str
    proof: str
    fields: list[WorkspaceField]
    lookup: str | None
    action: bool
    options: list[str]


class Source(Input):
    id: str
    label: str
    fields: dict[str, str]
    version: str


class PeriodLine(BaseModel):
    source: Source
    closing: Decimal | None
    unit: str | None


class WorksheetPreview(Input):
    statement: Text | None = None
    fields: dict[Name, Text] = Field(max_length=60)
    source: Source | None = None


class PreviewResult(BaseModel):
    allowed: bool
    summary: str
    verified_fields: list[str]
    supplied_fields: list[str]
    policy_version: str


class ScenarioInput(Input):
    fields: dict[Name, Text] = Field(max_length=60)
    source: Source


class ScenarioPreview(PreviewResult):
    source: Source


class SaveRecord(Command):
    business_id: UUID | None = None
    code: Key
    fields: dict[Name, Text] = Field(max_length=60)
    assignee: UUID | None = None
    due: date
    evidence: Text
    source: Source | None = None
    options: dict[Name, Name] = Field(default_factory=dict, max_length=10)


class Versioned(Command):
    version: int = Field(ge=1, strict=True)


class EditRecord(SaveRecord, Versioned):
    pass


class Verification(Input):
    evidence: Text
    summary: str = Field(min_length=1, max_length=2048)


class ReviewRecord(Versioned):
    verification: Verification | None = None
    decision: Literal["approve", "reject"]


class RecordView(BaseModel, from_attributes=True):
    id: UUID
    outlet: str
    code: str
    fields: dict[str, str]
    maker: UUID
    assignee: UUID
    due: date
    evidence: str
    source: Source | None
    assessment: dict[str, Any]
    options: dict[str, str]
    reviewer: UUID | None
    result: UUID | None
    state: str
    version: int


class History(BaseModel):
    actor: UUID
    at: datetime
    action: str
    reason: str
    snapshot: RecordView


class WorkView(BaseModel, from_attributes=True):
    id: UUID
    outlet: str
    kind: str
    reference: str
    maker: UUID
    parent: UUID | None
    origin: UUID | None
    reviewer: UUID | None
    state: str
    version: int
    details: dict[str, str]
    amount: Decimal
    remaining: Decimal
    currency: Literal["LKR"] = "LKR"


class Ticket(Command):
    action: Literal["ticket"]
    subject: Name
    message: Text = Field(min_length=1)


class Document(Command):
    action: Literal["invoice", "bill"]
    reference: Key
    party: Name
    amount: Money


class Schedule(Command):
    action: Literal["shift", "leave"]
    employee: UUID
    day: date


class Payroll(Command):
    action: Literal["payroll"]
    employee: UUID
    month: str = Field(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")
    extra: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    deductions: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class WorkDecision(Versioned):
    action: Literal["hire", "exit", "approve", "deny", "post", "present", "absent"]
    item: UUID


class StaffLink(Versioned):
    action: Literal["bind"]
    employee: UUID
    account: UUID


class StaffDocument(Command):
    action: Literal["document"]
    employee: UUID
    category: Literal["contract", "certificate", "notice"]
    evidence: UUID


class BuyerQuote(BaseModel):
    id: UUID
    version: int
    workflow: str
    state: str
    product: str
    sku: str
    quantity: str
    amount: Decimal
    valid: date


class AddressQuote(Versioned):
    action: Literal["address_quote"]
    item: UUID
    buyer: UUID


class QuoteDecision(Versioned):
    action: Literal["approve_quote", "reject_quote", "issue_quote"]
    item: UUID


class Depreciate(Versioned):
    action: Literal["depreciate"]
    item: UUID
    month: str = Field(pattern=r"^[1-9]\d{3}-(0[1-9]|1[0-2])$")


class OffsetCharge(Versioned):
    action: Literal["offset_charge"]
    item: UUID


WorkCommand = Annotated[
    Document
    | Schedule
    | Payroll
    | WorkDecision
    | StaffLink
    | StaffDocument
    | AddressQuote
    | QuoteDecision
    | Depreciate
    | OffsetCharge,
    Field(discriminator="action"),
]
