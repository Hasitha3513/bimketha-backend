from collections.abc import Callable
from datetime import UTC, date, datetime
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

from fastapi import HTTPException
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.features.governance.audit import record
from app.features.governance.service import require
from app.features.warehouse import scope as storage

from .models import Operation
from .schemas import Command, Result

OPERATORS = ("manager", "warehouse")
REVIEWERS = ("manager", "reviewer")


def today() -> date:
    return datetime.now(ZoneInfo("Asia/Colombo")).date()


def now() -> datetime:
    return datetime.now(UTC)


def check(condition: object, status: int = 409) -> None:
    if not condition:
        raise HTTPException(status)


def lock(db: Session, scope: str) -> None:
    db.execute(
        text("SELECT pg_advisory_xact_lock(hashtext('supply'),hashtext(:scope))"),
        {"scope": scope},
    )


def execute(
    db: Session,
    actor: UUID,
    outlet: str,
    action: str,
    data: Command,
    roles: tuple[str, ...],
    apply: Callable[[], Result],
    *,
    area: str,
) -> Result:
    require(db, actor, outlet, *roles, area=area, action=action)
    # Serialize commands within an outlet. Shared lots take row locks as well.
    lock(db, "outlet:" + outlet)
    storage.check_command(db, actor, outlet, action, data)
    payload = data.model_dump(mode="json")
    previous = db.scalar(
        select(Operation).where(
            Operation.actor == actor,
            Operation.outlet == outlet,
            Operation.action == action,
            Operation.key == data.key,
        )
    )
    if previous:
        if area == "packaging" and action in (
            "pack",
            "release",
            "reject",
            "review",
            "hold",
            "lift_hold",
            "recall",
            "cancel_pack",
        ):
            check(type(data).model_validate(previous.payload) == data)
        else:
            check(previous.payload == payload)
        return Result.model_validate(previous.result)
    result = apply()
    db.add(
        Operation(
            id=uuid4(),
            actor=actor,
            outlet=outlet,
            action=action,
            key=data.key,
            payload=payload,
            result=result.model_dump(mode="json"),
        )
    )
    record(db, actor, "supply." + action, result.id, outlet, data.reason)
    return result
