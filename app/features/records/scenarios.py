"""Compare staff assumptions and evaluate approved sandbox terms without posting."""

from decimal import Decimal, InvalidOperation
from typing import Any
from uuid import UUID

from fastapi import HTTPException
from pydantic import TypeAdapter, ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.features.governance.repository import latest
from app.features.inventory.commands import check

from .assistance import snapshot
from .models import WorkspaceRecord
from .schemas import Source, Text

ASSUMPTIONS = {
    "05-033": {"Projected monthly sales": "LKR/month", "Break-even sales": "LKR/month"},
    "05-039": {
        "Open leads": "leads",
        "Expected conversion": "%",
        "Average sale": "LKR/sale",
    },
    "06-046": {
        "Fixed expenses": "LKR",
        "Unit selling price": "LKR/unit",
        "Variable unit cost": "LKR/unit",
    },
    "06-047": {"Current turnover": "LKR", "Growth percent": "%"},
    "08-007": {
        "Conversion": "scale factor",
        "Precision": "decimal places",
        "Quantity to convert": "source units",
    },
    "09-005": {
        "Unit price": "LKR/unit",
        "Quantity": "units",
        "Freight": "LKR",
        "Competing total": "LKR",
    },
    "11-003": {"Distance km": "km", "Zone start": "km", "Zone end": "km"},
    "11-004": {"Rate": "LKR/parcel", "Parcel count": "parcels"},
    "12-042": {"Projected revenue": "LKR", "Proposed locations": "sites"},
    "12-057": {"Current sales": "LKR", "Prior sales": "LKR"},
    "12-058": {
        "Forecast orders": "orders",
        "Average order": "LKR/order",
        "Scenario expenses": "LKR",
    },
    "12-059": {
        "Daily capacity": "units/day",
        "Daily demand": "units/day",
        "Days simulated": "days",
        "Starting inventory": "units",
    },
    "14-002": {"Budget": "LKR", "Planned impressions": "impressions"},
}
# These values come only from the independent governance revision.
TERMS = {
    "06-030": ["Programme", "Promotion percent"],
    "06-041": ["Target", "Incentive"],
    "10-009": ["Price list", "Reseller rate"],
    "12-015": ["Policy", "Spend per point"],
    "12-016": ["Policy", "Tier minimum"],
    "12-017": ["Policy", "Condition"],
    "12-024": ["Policy", "Rate percent"],
    "12-025": ["Rate percent"],
    "12-033": ["Fee percent"],
    "12-049": ["Policy", "Trigger event"],
    "12-050": ["Allowed score"],
    "12-053": ["Currency", "Timezone"],
    "14-003": ["Policy", "Coupon percent"],
    "15-005": ["Escalation threshold"],
    "15-007": ["Policy", "Approver limit"],
    "15-008": ["Policy", "Rollout percent"],
}


def choices(
    db: Session, outlet: str, code: str, identity: str | None = None
) -> list[Source]:
    short = code[3:]
    if short in TERMS:
        r = latest(db, outlet, "sim-" + code)
        if (
            not r
            or not r.approved_by
            or r.approved_by == r.author
            or (identity and identity != str(r.id))
        ):
            return []
        try:
            terms = TypeAdapter(dict[str, Text]).validate_json(r.content)
        except ValidationError:
            return []
        if set(terms) != set(TERMS[short]) or not all(terms.values()):
            return []
        return [
            snapshot(
                code,
                outlet,
                r.id,
                f"Sandbox · {r.key} v{r.version}",
                (r.version, r.approved_by),
                **dict(sorted(terms.items())),
            )
        ]
    check(short in ASSUMPTIONS, 422)
    query = (
        select(WorkspaceRecord)
        .filter_by(outlet=outlet, code=code, state="approved")
        .order_by(WorkspaceRecord.id)
    )
    if identity is not None:
        try:
            query = query.where(WorkspaceRecord.id == UUID(identity))
        except ValueError:
            return []
    result = []
    for row in db.scalars(query):
        if (
            row.source
            or not row.reviewer
            or row.reviewer == row.maker
            or not row.assessment.get("signoff")
        ):
            continue
        fixed = {
            k: v for k, v in sorted(row.fields.items()) if k not in ASSUMPTIONS[short]
        }
        label = f"Original {row.id} v{row.version} · {row.evidence} · {row.assessment['summary']}"
        result.append(snapshot(code, outlet, row.id, label, row.version, **fixed))
    return result


def number(value: str) -> Decimal:
    try:
        n = Decimal(value)
        check(n.is_finite(), 422)
        return n
    except InvalidOperation as exc:
        raise HTTPException(422) from exc


def calculate(
    db: Session,
    outlet: str,
    code: str,
    fields: dict[str, str],
    selected: Source,
    *,
    preview: bool = False,
) -> tuple[Source, dict[str, Any]]:
    from . import policy

    rows = choices(db, outlet, code, selected.id)
    check(len(rows) == 1)
    template = rows[0]
    if preview:
        check(template == selected)
    result = policy.assess(code, fields, template)
    label = template.label
    short = code[3:]
    if short in ASSUMPTIONS:
        baseline = db.get_one(WorkspaceRecord, UUID(template.id))
        changes = []
        for name, unit in ASSUMPTIONS[short].items():
            old, new = baseline.fields[name], fields[name]
            if number(old) != number(new):
                changes.append(f"{name} {old} → {new} {unit}")
        check(changes, 422)
        label += " · " + " · ".join(changes)
    label += " · Preview: " + result["summary"]
    stamp = (
        template.version,
        policy.VERSION,
        sorted(fields.items()),
        label,
        result["allowed"],
    )
    bound = snapshot(code, outlet, template.id, label, stamp, **template.fields)
    if not preview:
        check(bound == selected)
    return bound, result
