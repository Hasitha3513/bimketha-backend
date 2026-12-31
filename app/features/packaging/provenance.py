"""Capture lot evidence under the supply lock. Never copy private fields to a QR."""

from datetime import date
from uuid import NAMESPACE_URL, UUID, uuid5

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance import provenance as policies
from app.features.inventory.commands import check, today
from app.features.warehouse.models import Purchase

from .models import Batch
from .schemas import BatchDecision, Evidence, PackRun, Passport, Record


def reference(db: Session, outlet: str, day: date) -> str:
    name = outlet.upper()
    if len(name) > 36 or outlet != outlet.lower():
        name = name[:22] + "-" + uuid5(NAMESPACE_URL, outlet).hex[:12].upper()
    prefix = f"{name}-{day:%Y%m%d}-"
    # Outlet commands are serialized. Never reuse a cancelled or rejected number.
    codes = db.scalars(
        select(Batch.code).where(
            Batch.outlet == outlet, Batch.code.startswith(prefix, autoescape=True)
        )
    )
    last = max(
        (int(s[len(prefix) :]) for s in codes if s[len(prefix) :].isdigit()), default=0
    )
    # Supplier and legacy batch codes share the same namespace. A coincident
    # supplier label must not permanently block packing for this date.
    while True:
        last += 1
        candidate = f"{prefix}{last:05d}"
        check(len(candidate) <= 64)
        if not db.scalar(
            select(Purchase.id).filter_by(code=candidate)
        ) and not db.scalar(select(Batch.id).filter_by(code=candidate)):
            return candidate


def verify(e: Evidence, expiry: date, rules: policies.Rules) -> None:
    check(e.manufactured <= today() and e.manufactured < expiry, 422)
    check(bool(e.certificate) == bool(e.certificate_rights), 422)
    check(not rules.certificate or e.certificate, 422)
    check((expiry - today()).days >= rules.minimum_days)
    check(e.category == "retail" or rules.samples)


def capture(
    db: Session, outlet: str, data: PackRun, expiry: date
) -> tuple[str, Record | None]:
    policy = policies.active(db, outlet)
    if not policy:
        if not data.code or data.evidence:
            raise HTTPException(422)
        return data.code, None
    e = data.evidence
    if not e or data.code:
        raise HTTPException(422)
    verify(e, expiry, policy.proposal.rules)
    for earlier in db.scalars(select(Batch).filter_by(source=data.order)):
        previous = earlier.provenance
        check((previous["category"] if previous else "retail") == e.category)
        if previous and earlier.state not in ("cancelled", "rejected"):
            check(
                previous["manufactured"] == e.manufactured.isoformat()
                and previous["origin"] == e.origin
            )
    return reference(db, outlet, e.manufactured), Record(
        **e.model_dump(), version=policy.version
    )


def inspect(db: Session, b: Batch, data: BatchDecision, actor: UUID) -> None:
    policy = policies.active(db, b.outlet)
    if not policy:
        return
    if not b.provenance:
        if data.action == "release":
            raise HTTPException(
                409, "Unverified run. Reject or cancel and start a documented run."
            )
        return
    record = Record.model_validate(b.provenance)
    check(data.inspection, 422)
    rules = policy.proposal.rules
    if data.action == "release":
        check(rules.release and record.category == "retail")
        verify(record, b.expiry, rules)
        record.publish_origin = rules.origin
        record.publish_dates = rules.dates
    record.qc = data.inspection
    record.reviewer = actor
    record.approved_version = policy.version
    b.provenance = record.model_dump(mode="json")


def public(db: Session, b: Batch, source: Purchase, day: date) -> Passport:
    policy = policies.active(db, b.outlet)
    record = Record.model_validate(b.provenance) if b.provenance else None
    rules = policy.proposal.rules if policy else None
    dates = not rules or bool(record and record.publish_dates and rules.dates)
    origin = (
        record.origin
        if record and record.publish_origin and rules and rules.origin
        else None
    )
    return Passport(
        code=b.code,
        sku=b.sku,
        size_g=b.size_g,
        product=source.slug if record else None,
        origin=origin,
        manufactured=record.manufactured if dates and record else None,
        expiry=b.expiry if dates else None,
        blocked=b.held or b.recalled or source.recalled or b.expiry < day,
        recalled=b.recalled or source.recalled,
    )
