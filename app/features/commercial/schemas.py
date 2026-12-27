from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field, model_validator

from app.features.governance.schemas import Key
from app.features.identity.schemas import Input, Name
from app.features.inventory.schemas import Command, Nonnegative
from app.features.partners.schemas import Amount, Rate

Decision = Annotated[str, Field(pattern=r"^D(0[1-9]|1[0-4])$")]
Text = Annotated[str, Field(min_length=1, max_length=500, pattern=r"\S")]

# Named decision fields are reviewed text, never executable expressions.
SUBJECTS = {
    "D01": ("Agent bonus", ["Eligible sales", "Return window", "Reversals"]),
    "D02": (
        "Franchise royalty",
        ["Turnover basis", "Exclusions and refunds", "Settlement and offsets"],
    ),
    "D03": (
        "Tax",
        ["Jurisdiction", "Taxable items and exemptions", "Disclosure and returns"],
    ),
    "D04": (
        "Commission payout",
        ["Clearing delay", "Holds", "Payout approval", "Reversals"],
    ),
    "D05": ("Settlement", ["Cycle", "Deductions", "Dispute authority"]),
    "D06": (
        "Delivery and returns",
        [
            "Service areas",
            "Timing and charges",
            "Cancellation",
            "Returns",
            "Customer copy",
        ],
    ),
    "D07": (
        "Batch provenance",
        ["Batch reference", "Verification", "Provenance rights"],
    ),
    "D08": (
        "Refunds",
        [
            "Tender allocation",
            "Discounts and rewards",
            "Restock",
            "Differences",
            "Approval threshold",
        ],
    ),
    "D09": (
        "Loyalty",
        ["Eligibility and exclusions", "Expiry", "Clawbacks", "Prospective changes"],
    ),
    "D10": ("Access", ["Permissions", "Separation of duties", "Delegation period"]),
    "D11": (
        "Offline exposure",
        ["Tender restrictions", "Receipt limit", "Queue limit", "Exception process"],
    ),
    "D12": (
        "Collection",
        ["Stock location", "Uncollected goods", "Liability", "Release timing"],
    ),
    "D13": (
        "Referrals",
        [
            "Online and offline eligibility",
            "Commission basis",
            "Self referral",
            "Clearance",
        ],
    ),
    "D14": ("Wholesale credit", ["Credit terms", "Aging", "Enforcement", "Overrides"]),
}
MODES = {
    "D01": [
        "disabled",
        "fixed",
        "percent",
        "threshold",
        "monthly_target",
        "whole",
        "progressive",
    ],
    "D02": ["disabled", "free", "fixed", "percent", "combined", "progressive"],
    "D03": ["disabled", "inclusive", "exclusive", "exempt", "zero"],
}
SCOPES = {
    "D01": ["all", "agent"],
    "D02": ["all", "franchise", "outlet"],
    "D03": ["all", "category", "product", "invoice"],
}


class Band(Input):
    start: Amount
    rate: Rate


class CommercialPlan(Input):
    decision: Decision
    name: Name
    reference: Name
    starts: date
    ends: date
    terms: dict[str, Text] = Field(max_length=6)
    mode: Key
    scope: Key = "all"
    target: Key | None = None
    rate: Rate = Decimal(0)
    fixed: Amount = Decimal(0)
    threshold: Amount = Decimal(0)
    minimum: Amount = Decimal(0)
    cap: Amount = Decimal(0)
    bands: list[Band] = Field(default_factory=list, max_length=20)

    @model_validator(mode="after")
    def validate_terms(self) -> Self:
        d, m = self.decision, self.mode
        if self.starts > self.ends or set(self.terms) != set(SUBJECTS[d][1]):
            raise ValueError("Check dates and required decision fields")
        if m not in MODES.get(d, ["guidance"]) or self.scope not in SCOPES.get(
            d, ["all"]
        ):
            raise ValueError("Unsupported decision mode or scope")
        if (self.scope == "all") != (self.target is None):
            raise ValueError("Select an assignment for scoped terms")
        if self.scope in ("agent", "franchise"):
            self.target = str(UUID(str(self.target)))
        if self.rate and m not in ("percent", "combined", "inclusive", "exclusive"):
            raise ValueError("Rate does not apply")
        if self.fixed and m not in ("fixed", "threshold", "monthly_target", "combined"):
            raise ValueError("Fixed amount does not apply")
        if bool(self.threshold) != (m in ("threshold", "monthly_target")):
            raise ValueError("Threshold mismatch")
        if (self.cap or self.minimum) and (
            d not in ("D01", "D02") or m in ("disabled", "free")
        ):
            raise ValueError("Limits do not apply")
        if d == "D02" and self.cap and self.cap < self.minimum:
            raise ValueError("Cap below minimum")
        if m in ("whole", "progressive"):
            starts = [b.start for b in self.bands]
            if len(starts) < 2 or starts[0] != 0 or starts != sorted(set(starts)):
                raise ValueError("Increasing bands from zero required")
        elif self.bands:
            raise ValueError("Bands do not apply")
        return self


class CommercialSample(Input):
    base: Amount
    refund: Amount = Decimal(0)
    day: date

    @model_validator(mode="after")
    def valid_refund(self) -> Self:
        if self.refund > self.base:
            raise ValueError("Refund exceeds basis")
        return self


class Trial(Input):
    plan: CommercialPlan
    sample: CommercialSample


class Calculation(BaseModel):
    original: Decimal
    amount: Decimal
    change: Decimal
    net: Decimal
    total: Decimal
    currency: Literal["LKR"] = "LKR"
    sandbox: Literal[True] = True


class Write(Command):
    version: Nonnegative


class Propose(Write):
    action: Literal["draft"]
    plan: CommercialPlan


class CommercialReview(Write):
    action: Literal["submit", "approve", "reject", "apply", "restore", "withdraw"]
    target: UUID
    evidence: Text


class Freeze(Write):
    action: Literal["freeze"]
    target: UUID
    sample: CommercialSample
    subject: Key
    product: Key | None = None
    category: Key | None = None
    period_start: date

    @model_validator(mode="after")
    def period(self) -> Self:
        if self.period_start > self.sample.day:
            raise ValueError("Invalid period")
        return self


CommercialCommand = Annotated[
    Propose | CommercialReview | Freeze, Field(discriminator="action")
]


class CommercialEvent(BaseModel, from_attributes=True):
    id: UUID
    version: int
    action: str
    actor: UUID
    at: datetime
    revision: UUID
    source: UUID | None
    reason: str
    evidence: str | None
    plan: CommercialPlan
    snapshot: Freeze | None
    calculation: Calculation | None


class PolicyDesk(BaseModel):
    as_of: date
    effective_guidance: UUID | None
    actor: UUID
    role: str
    title: str
    fields: list[str]
    modes: list[str]
    scopes: list[str]
    events: list[CommercialEvent]
    sandbox: Literal[True] = True
    live_enabled: Literal[False] = False


class CommercialStatement(BaseModel):
    revision: UUID
    name: str
    start: date
    end: date
    result: Calculation
