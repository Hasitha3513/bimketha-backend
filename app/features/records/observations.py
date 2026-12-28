"""Signed, non-production device and provider evidence. No posting authority."""

import hmac
import re
import time
from datetime import UTC, date, timedelta
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import AwareDatetime, BaseModel, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import DB
from app.features.governance.schemas import Key
from app.features.identity.schemas import Input, Name
from app.features.inventory.commands import check, lock, now

from .assistance import snapshot
from .models import Observation, WorkspaceRecord
from .schemas import Source

# Whitelist each measurement. Limits and service objectives stay with the reviewer.
READINGS = {
    "07-011": ("Bill", "Amount", "Connection", "Payment method"),
    "07-015": ("Bill", "Cashier", "Items", "Total", "Status", "Hold minutes"),
    "07-018": ("Reference", "Reason", "Retry count"),
    "07-026": (
        "Reference",
        "Amount",
        "Issued date",
        "Basket subtotal",
        "Display discount",
    ),
    "07-029": (
        "Printer",
        "Scanner",
        "Cash drawer",
        "Customer display",
        "Peripheral self-test",
    ),
    "09-021": ("Temperature", "Humidity", "Active sensors", "Alerts"),
    "09-022": ("Equipment", "Location", "Next service", "Calibration", "Status"),
    "12-052": ("API health", "Webhooks", "Failed jobs", "Availability"),
    "12-054": ("Active sessions", "Security alerts", "Last backup", "Restore test"),
    "15-012": ("Availability", "Error rate", "Queue depth", "Latency"),
}
WINDOW = timedelta(minutes=5)
bridge = APIRouter(tags=["records"])


class Query(Input):
    operation: UUID
    subject: Key


class Event(Query):
    outlet: Key
    code: Key
    provider: Key
    event: UUID
    observed: AwareDatetime
    fields: dict[Name, Name] = Field(max_length=8)


class Receipt(BaseModel):
    event: UUID
    operation: UUID
    status: Literal["recorded", "delayed"]


class Result(BaseModel):
    status: Literal["missing", "delayed", "recorded"]
    source: Source | None = None


def validate(data: Event) -> None:
    from .policy import DIRECTORY

    short = data.code[3:]
    check(data.code in DIRECTORY and short in READINGS, 422)
    fields = data.fields
    check(set(fields) == set(READINGS[short]), 422)
    for name in ("Bill", "Reference", "Printer", "Equipment"):
        if name in fields:
            check(fields[name] == data.subject, 422)
    for spec in DIRECTORY[data.code]["fields"]:
        key = spec["label"]
        if key not in fields:
            continue
        v = fields[key]
        kind = spec["kind"]
        if kind == "choice":
            check(v in spec["options"], 422)
        elif kind == "date":
            try:
                check(date.fromisoformat(v).isoformat() == v, 422)
            except ValueError as exc:
                raise HTTPException(422) from exc
        elif kind == "zero" or key in ("Failed jobs", "Retry count", "Hold minutes"):
            check(re.fullmatch(r"[0-9]{1,9}", v), 422)
        elif kind in ("positive", "money", "signed", "percent") or key in (
            "Humidity",
            "Error rate",
            "Latency",
        ):
            check(re.fullmatch(r"-?[0-9]{1,12}(?:[.][0-9]{1,2})?", v), 422)
            n = Decimal(v)
            if kind != "signed":
                check(n >= 0, 422)
            if kind == "positive":
                check(n > 0, 422)
            if kind == "percent" or key in ("Humidity", "Error rate"):
                check(n <= 100, 422)
        else:
            check(
                re.fullmatch(r"[A-Za-z0-9_.:/ -]{1,80}", v)
                and not re.search(r"(?:[0-9][ -]?){13}", v),
                422,
            )


def delayed(row: Observation) -> bool:
    return row.received - row.observed > WINDOW


def receive(db: Session, data: Event) -> Receipt:
    validate(data)
    lock(db, f"observation-event:{data.outlet}/{data.provider}/{data.event}")
    lock(db, f"observation-op:{data.outlet}/{data.code}/{data.operation}")
    row = db.scalar(
        select(Observation).filter_by(
            outlet=data.outlet, provider=data.provider, event=data.event
        )
    )
    if row:
        check(all(getattr(row, k) == v for k, v in data.model_dump().items()))
    else:
        check(
            not db.scalar(
                select(Observation.id).filter_by(
                    outlet=data.outlet, code=data.code, operation=data.operation
                )
            )
        )
        received = now()
        check(data.observed <= received, 422)
        row = Observation(**data.model_dump(), received=received)
        db.add(row)
        db.flush()
    return Receipt(
        event=row.event,
        operation=row.operation,
        status="delayed" if delayed(row) else "recorded",
    )


async def authenticated(
    request: Request,
    data: Event,
    x_timestamp: str = Header(pattern="^[0-9]{10}$"),
    x_signature: str = Header(pattern="^[a-f0-9]{64}$"),
) -> Event:
    keys: dict[str, SecretStr] = request.app.state.config.observation_keys
    check(keys, 503)
    secret = keys.get(f"{data.outlet}/{data.code}/{data.provider}")
    if not secret or len(secret.get_secret_value()) < 32:
        raise HTTPException(401)
    signed = x_timestamp.encode() + b"." + await request.body()
    expected = hmac.digest(secret.get_secret_value().encode(), signed, "sha256").hex()
    check(
        abs(time.time() - int(x_timestamp)) <= WINDOW.total_seconds()
        and hmac.compare_digest(expected, x_signature),
        401,
    )
    return data


@bridge.post("/observations/callback")
def callback(db: DB, data: Annotated[Event, Depends(authenticated)]) -> Receipt:
    return receive(db, data)


def lookup(db: Session, outlet: str, code: str, query: Query) -> Result:
    check(code.startswith("UX-") and code[3:] in READINGS, 422)
    row = db.scalar(
        select(Observation).filter_by(
            outlet=outlet, code=code, operation=query.operation, subject=query.subject
        )
    )
    if not row:
        return Result(status="missing")
    if delayed(row):
        return Result(status="delayed")
    when = row.observed.astimezone(UTC).isoformat()
    label = (
        f"Test evidence · {row.provider} · {row.subject} · {when} · event {row.event}"
    )
    return Result(
        status="recorded",
        source=snapshot(
            code,
            outlet,
            row.operation,
            label,
            (row.id, row.event),
            **dict(sorted(row.fields.items())),
        ),
    )


def verify(
    db: Session,
    outlet: str,
    code: str,
    source: Source,
    options: dict[str, str] | None = None,
    target: UUID | None = None,
) -> None:
    try:
        operation = UUID(source.id)
    except ValueError as exc:
        raise HTTPException(422) from exc
    row = db.scalar(
        select(Observation).filter_by(outlet=outlet, code=code, operation=operation)
    )
    if not row:
        raise HTTPException(409)
    check(
        source
        == lookup(
            db, outlet, code, Query(operation=operation, subject=row.subject)
        ).source
    )
    if options is not None:
        check(options == {"Operation": str(operation), "Subject": row.subject})
        # All worksheet writes are serialized by records:<outlet>.
        q = (
            select(WorkspaceRecord.id)
            .filter_by(outlet=outlet, code=code)
            .where(WorkspaceRecord.source["id"].astext == source.id)
        )
        if target:
            q = q.where(WorkspaceRecord.id != target)
        check(not db.scalar(q))
