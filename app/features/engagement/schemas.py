from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Any, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, Field, StrictBool, StringConstraints

from app.features.cart.schemas import Item
from app.features.catalog.schemas import Slug
from app.features.identity.schemas import Name
from app.features.inventory.schemas import Command

Body = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True, min_length=1, max_length=4000, pattern=r"^[^\x00]+$"
    ),
]
Locale = Literal["en", "si", "ta"]


class Bundle(Command):
    title: Name
    items: list[Item] = Field(min_length=1, max_length=50)


class Gift(Bundle):
    action: Literal["gift"]
    recipient: Name
    message: Body


class Refill(Bundle):
    action: Literal["plan"]
    days: Literal[7, 14, 30, 60]
    due: date


class Change(Command):
    target: UUID
    version: int = Field(strict=True, ge=1)


class MemberChange(Change):
    action: Literal[
        "pause", "resume", "cancel", "prepare", "collect", "read", "archive", "flag"
    ]


class Attempt(Change):
    action: Literal["attempt"]
    answer: Name


class Consent(Command):
    action: Literal["consent"]
    enabled: StrictBool
    locale: Locale
    version: int = Field(strict=True, ge=0)


class Story(Command):
    action: Literal["review", "community_recipe"]
    title: Name
    body: Body
    locale: Locale
    slug: Slug
    rating: int = Field(strict=True, ge=1, le=5)


class ContentDraft(Command):
    action: Literal["page", "guide", "recipe"]
    title: Name
    body: Body
    locale: Locale
    slug: Slug
    media: str | None = Field(
        default=None, pattern=r"^/media/[A-Za-z0-9_-]+\.(jpeg|jpg|png|webp)$"
    )
    base: int = Field(strict=True, ge=0)


class Lesson(Command):
    action: Literal["course"]
    origin: UUID
    locale: Locale


class Template(Command):
    action: Literal["template"]
    title: Name
    en: Body
    si: Body
    ta: Body


class Rule(Command):
    action: Literal["rule"]
    metric: Literal[
        "stock",
        "expiry",
        "payments",
        "returns",
        "failures",
        "tickets",
        "variance",
        "payouts",
        "overdue",
    ]
    operator: Literal["le", "ge"]
    threshold: Decimal = Field(ge=0, max_digits=16, decimal_places=2)
    task: Literal["task", "risk", "review"]


class StaffChange(Change):
    action: Literal[
        "submit",
        "approve",
        "reject",
        "publish",
        "unpublish",
        "discard",
        "evaluate",
        "resolve",
        "dismiss",
    ]


class ContentEdit(Change):
    action: Literal["revise"]
    title: Name
    body: Body


class EngagementSchedule(Change):
    action: Literal["schedule"]
    due: AwareDatetime
    audience: Literal["all", "en", "si", "ta"] = "all"


class JobControl(Change):
    action: Literal["run_due", "retry_job", "stop_job"]


class Delivery(Change):
    action: Literal["notify"]
    recipient: UUID


MemberCommand = Annotated[
    Gift | Refill | MemberChange | Attempt | Consent | Story | ContentEdit,
    Field(discriminator="action"),
]
StaffCommand = Annotated[
    ContentDraft
    | Lesson
    | Template
    | Rule
    | StaffChange
    | ContentEdit
    | Delivery
    | EngagementSchedule
    | JobControl,
    Field(discriminator="action"),
]


class EngagementView(BaseModel, from_attributes=True):
    id: UUID
    kind: str
    state: str
    version: int
    parent: UUID | None
    details: dict[str, Any]
    created: datetime


class StaffView(EngagementView):
    owner: UUID
    reviewer: UUID | None


class Report(BaseModel):
    outlet: str
    currency: Literal["LKR"] = "LKR"
    online: Decimal
    till: Decimal
    net: Decimal
    published: int
    active_plans: int
    pending_refills: int
    certificates: int
    open_tasks: int
    metrics: dict[str, Decimal]
