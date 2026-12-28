import json
import shutil
import subprocess
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any

from fastapi import HTTPException

from app.features.inventory.commands import check, today

from . import assistance, evidence, observations, periods, plans, routing, scenarios
from .schemas import Source

ROOT = Path(__file__).parent
VERSION = sha256((ROOT / "rules.cjs").read_bytes()).hexdigest()
DIRECTORY: dict[str, dict[str, Any]] = json.loads((ROOT / "directory.json").read_text())
LOOKUPS = {
    **dict.fromkeys(["05-001", "05-019", "07-008", "12-026"], "member"),
    **dict.fromkeys(
        [
            "05-007",
            "06-011",
            "07-024",
            "09-011",
            "09-012",
            "09-014",
            "09-020",
            "12-008",
            "12-039",
        ],
        "stock",
    ),
    **dict.fromkeys(["05-010", "11-007", "12-011", "12-013"], "payment"),
    **dict.fromkeys(["06-024", "06-025", "07-021", "07-022", "12-037"], "drawer"),
    **dict.fromkeys(
        ["08-008", "08-010", "08-013", "08-030", "09-007", "09-008"], "supply"
    ),
    **dict.fromkeys(["13-005", "13-006", "13-008"], "document"),
    **dict.fromkeys(["13-013", "13-014", "13-015", "13-017"], "books"),
    "15-002": "ticket",
}
ACTIONS = {
    "05-031": "slug sku valid discount freight consent",
    "10-005": "slug sku valid discount freight consent",
    "06-009": "rate",
    "07-003": "",
    "07-021": "",
    "07-022": "",
    "08-013": "batch sku waste rejects",
    "09-002": "contact",
    "09-006": "supplier slug grams reference",
    "09-007": "bin",
    "09-008": "",
    "13-004": "month centre",
    "13-005": "",
    "13-006": "",
    "13-008": "",
    "13-010": "month centre",
    "13-012": "month centre",
    "14-012": "question answer",
    "14-014": "title content",
    "15-002": "",
}


def spec(code: str) -> dict[str, Any]:
    check(code in DIRECTORY, 404)
    short = code[3:]
    return dict(
        DIRECTORY[code],
        code=code,
        preview=short not in ACTIONS
        and short not in LOOKUPS
        and short not in routing.REFERENCES
        and short not in plans.INPUTS,
        registry=evidence.kind(short),
        readings=observations.READINGS.get(short),
        assumptions=scenarios.ASSUMPTIONS.get(short),
        terms=scenarios.TERMS.get(short),
        period="report"
        if short in periods.REPORTS
        else "reconcile"
        if short in periods.CHECKS
        else None,
        assistance=assistance.GROUPS.get(short),
        desk=routing.desk(short),
        reference=routing.REFERENCES.get(short)
        if short not in LOOKUPS and short not in ACTIONS
        else None,
        reversal=routing.REVERSALS.get(short),
        lookup=LOOKUPS.get(short),
        action=short in ACTIONS,
        execution_hint=plans.GUIDE.get(short),
        options=plans.INPUTS.get(short, ACTIONS.get(short, "").split()),
    )


def evaluate(
    items: list[tuple[str, list[str], str | None]],
) -> list[dict[str, Any] | None]:
    runtime = shutil.which("node")
    if not runtime:
        raise HTTPException(503)
    try:
        process = subprocess.run(
            [runtime, str(ROOT / "rules.cjs")],
            input=json.dumps({"day": str(today()), "items": items}),
            text=True,
            capture_output=True,
            check=True,
            timeout=5,
            env={},
        )
        result: list[dict[str, Any] | None] = json.loads(process.stdout)
        return result
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        raise HTTPException(503) from error


def assess(code: str, fields: dict[str, str], source: Source | None) -> dict[str, Any]:
    names = [i["label"] for i in spec(code)["fields"]]
    check(set(fields) == set(names), 422)
    if source:
        check(all(fields[k] == v for k, v in source.fields.items()))
    result = evaluate(
        [(code, [fields[k] for k in names], source.id if source else None)]
    )[0]
    if result is None:
        raise HTTPException(422)
    if (
        source
        and code == "UX-06-018"
        and Decimal(fields["Physical count"]) != Decimal(fields["Units"])
    ):
        result.update(
            allowed=False, summary="Reconcile the physical count with outlet stock."
        )
    if source and code == "UX-08-010":
        _, grams, pouches = source.version.split("/")
        planned = Decimal(fields["Planned units"])
        if planned > int(pouches) or planned * int(fields["Fill grams"]) > int(grams):
            result.update(
                allowed=False, summary="Insufficient batch mass or free pouches"
            )
    if source and code == "UX-09-016":
        result.update(
            amount=fields["Amount"],
            summary=f"Inventory carrying value · {fields['Amount']} LKR",
        )
    if source and code == "UX-09-012":
        result["summary"] = (
            f"{fields['Quantity']} units in transit · {fields['Batch']} · {fields['Destination']}"
        )
    if source and not spec(code)["action"]:
        result["proof_label"] = spec(code)["proof"]
        result["source_id"] = source.id
    result["policy_version"] = VERSION
    if "amount" in result:
        result["amount"] = str(result["amount"])
    return result
