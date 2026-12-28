import csv
import json
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlalchemy import event

from app.core.config import Settings
from app.db.database import build_engine
from app.features.catalog.import_schemas import ImportFile
from app.features.catalog.imports import COLUMNS, parse
from app.features.records.evidence import DOCUMENTS, LIVE, RESTRICTED
from app.features.records.observations import READINGS
from app.features.records.periods import CHECKS, REPORTS
from app.features.records.scenarios import ASSUMPTIONS, TERMS
from scripts.db_review import DatabasePlan, inventory

ROOT = Path("resource")


def test_products() -> None:
    assert (ROOT / "catalog-template.csv").read_text().splitlines() == [
        ",".join(COLUMNS)
    ]
    result = parse(ImportFile(csv_text=(ROOT / "catalog-synthetic.csv").read_text()))
    assert not result.errors
    assert [(r.draft.packs[0].size, r.draft.packs[0].price) for r in result.rows] == [
        (100, Decimal(1250)),
        (100, Decimal(750)),
    ]


def test_offline_plan() -> None:
    data = json.loads((ROOT / "database-plan.example.json").read_text())
    plan = DatabasePlan.model_validate(data)
    for invalid in [
        {"sslmode": "prefer"},
        {"runtime_role": plan.migration_role},
        {"runtime_role": "postgres"},
        {"schema_revision": "0001"},
        {"private_network": False},
        {"automatic_backups": False},
        {"trusted_ca": False},
        {"password": "example"},
        {"restore_tested": False},
        {"secrets_external": False},
        {"postgres_major": 16},
    ]:
        with pytest.raises(ValidationError):
            DatabasePlan.model_validate(data | invalid)


def test_inventory_read_only() -> None:
    engine = build_engine(Settings())
    statements: list[str] = []
    event.listen(
        engine,
        "before_cursor_execute",
        lambda conn, cursor, statement, params, ctx, many: statements.append(statement),
    )
    try:
        report = inventory(engine)
        assert statements[0].endswith("READ ONLY")
        assert all(
            s.strip().startswith(("SELECT ", "SHOW ", "SET ")) for s in statements
        )
        assert report["release_authorized"] is False
        rows = report["rows"]
        assert (
            isinstance(rows, dict)
            and "accounts" in rows
            and "catalog_import_events" in rows
        )
        assert all(type(n) is int and n >= 0 for n in rows.values())
        assert report["tables"] == len(rows)
    finally:
        engine.dispose()


def test_manual_review_scope() -> None:
    with (ROOT / "stage-f.csv").open() as src:
        pending = {r["ID"]: r for r in csv.DictReader(src) if not r["Outlet fields"]}
    with (ROOT / "stage-h-review.csv").open() as src:
        reviewed = list(csv.DictReader(src))
    assert len(reviewed) == len(pending) == 110
    assert set(pending) == {r["ID"] for r in reviewed}
    expected = {
        "UX-" + code: "I.01" if code in REPORTS else "I.02" for code in REPORTS | CHECKS
    }
    expected.update({"UX-" + c: "I.03" for c in set(LIVE) | set(RESTRICTED)})
    expected.update({"UX-" + c: "I.04" for c in DOCUMENTS})
    expected.update({"UX-" + c: "I.05" for c in ASSUMPTIONS})
    expected.update({"UX-" + c: "I.06" for c in TERMS})
    expected.update({"UX-" + c: "I.07" for c in READINGS})
    with (ROOT / "stage-i.csv").open() as src:
        rows = list(csv.DictReader(src))
    assert len(rows) == len(expected) == 110
    assert {r["ID"]: r["Stage"] for r in rows if r["Verified"] == "✓"} == expected
    for row in reviewed:
        assert row["Reviewed"] == "✓"
        assert row["Automation implemented"] == ("✓" if row["ID"] in expected else "")
        assert row["Staff evidence"] == pending[row["ID"]]["Staff fields"]
        assert row["Needed source"] and row["Acceptance test"]


def test_production_mode_stays_disabled(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEPLOYMENT", "production")
    with pytest.raises(ValidationError) as error:
        Settings()
    assert ("deployment",) in {item["loc"] for item in error.value.errors()}
