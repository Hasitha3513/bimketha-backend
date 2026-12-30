"""Owner-authored D11 policy revisions, isolated from generic policy commands."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from typing import Annotated, Literal, Self
from uuid import UUID

from fastapi import HTTPException
from pydantic import AwareDatetime, BaseModel, Field, StrictBool, model_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.identity.schemas import Input
from app.features.identity.service import active_account

from .models import Policy
from .repository import latest
from .roles import DEFAULTS, LEGACY, admin
from .schemas import Key, Reason

Amount = Annotated[Decimal, Field(gt=0, max_digits=14, decimal_places=2)]


class OfflineRules(Input):
    enabled: StrictBool = True
    receipt: Amount = Decimal(25000)
    total: Amount = Decimal(100000)
    tickets: int = Field(default=10, ge=1, le=100, strict=True)
    minutes: int = Field(default=240, ge=1, le=1440, strict=True)
    auto_sync: StrictBool = True
    earn: StrictBool = True
    restricted_roles: list[Key] = Field(default_factory=list, max_length=26)

    @model_validator(mode="after")
    def validate_total(self) -> Self:
        if len(set(self.restricted_roles)) != len(self.restricted_roles) or not set(
            self.restricted_roles
        ) <= set(DEFAULTS) | set(LEGACY):
            raise ValueError("Choose distinct roles")
        if self.receipt > self.total:
            raise ValueError("Total must cover one receipt")
        return self


class ProposeOffline(Reason):
    action: Literal["propose_offline"]
    key: UUID
    device: Key | None = None
    version: int = Field(ge=0, strict=True)
    rules: OfflineRules | None
    until: AwareDatetime | None = None


class ApproveOffline(Reason):
    action: Literal["approve_offline"]
    key: UUID
    device: Key | None = None
    revision: UUID


class OfflineRevision(BaseModel):
    id: UUID
    version: int
    author: UUID
    approved_by: UUID | None
    proposal: ProposeOffline


class OfflinePanel(BaseModel):
    version: int
    device: str
    active: OfflineRevision | None
    pending: OfflineRevision | None
    history: list[OfflineRevision]


def policy_key(device: str) -> str:
    return "d11:" + device


def revisions(db: Session, outlet: str, device: str) -> list[Policy]:
    return list(
        db.scalars(
            select(Policy)
            .filter_by(outlet=outlet, key=policy_key(device))
            .order_by(Policy.version.desc())
        )
    )


def panel(db: Session, outlet: str, device: str) -> OfflinePanel:
    rows = revisions(db, outlet, device)

    def show(p: Policy) -> OfflineRevision:
        return OfflineRevision(
            id=p.id,
            version=p.version,
            author=p.author,
            approved_by=p.approved_by,
            proposal=ProposeOffline.model_validate_json(p.content),
        )

    at = datetime.now(UTC)
    approved = [show(p) for p in rows if p.approved_by]
    return OfflinePanel(
        active=next(
            (r for r in approved if not r.proposal.until or r.proposal.until > at), None
        ),
        device=device,
        version=rows[0].version if rows else 0,
        pending=show(rows[0]) if rows and not rows[0].approved_by else None,
        history=approved[:10],
    )


def effective(
    db: Session, outlet: str, device: str, at: datetime
) -> tuple[OfflineRules, datetime | None]:
    def selected(code: str) -> ProposeOffline | None:
        for row in revisions(db, outlet, code):
            if row.approved_by:
                p = ProposeOffline.model_validate_json(row.content)
                if not p.until or p.until > at:
                    return p
        return None

    base = selected("")
    custom = selected(device)
    rules = (base.rules if base else None) or OfflineRules()
    if custom and custom.rules:
        rules = custom.rules.model_copy(
            update={"enabled": rules.enabled and custom.rules.enabled}
        )
    return rules, min((p.until for p in (base, custom) if p and p.until), default=None)


def change(
    db: Session, actor: UUID, outlet: str, data: ProposeOffline | ApproveOffline
) -> UUID:
    g = admin(db, actor, outlet)
    key = policy_key(data.device or "")
    head = latest(db, outlet, key)
    now = datetime.now(UTC)
    if isinstance(data, ProposeOffline):
        if g.role != "business_owner":
            raise HTTPException(403)
        if (head.version if head else 0) != data.version:
            raise HTTPException(409)
        if data.until and not now < data.until <= min(
            g.expires, now + timedelta(hours=1)
        ):
            raise HTTPException(422)
        if not data.device and not data.rules:
            raise HTTPException(422)
        row = Policy(
            outlet=outlet,
            author=actor,
            key=key,
            version=data.version + 1,
            content=data.model_dump_json(),
        )
        db.add(row)
        db.flush()
        return row.id
    if not head or head.id != data.revision or head.approved_by:
        raise HTTPException(409)
    if actor == head.author:
        raise HTTPException(403)
    active_account(db, head.author)
    owner = admin(db, head.author, outlet)
    if owner.role != "business_owner":
        raise HTTPException(403)
    until = ProposeOffline.model_validate_json(head.content).until
    if until and not now < until <= owner.expires:
        raise HTTPException(409)
    head.approved_by = actor
    return head.id
