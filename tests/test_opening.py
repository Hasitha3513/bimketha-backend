import json
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from app.core.config import Settings
from app.db.database import build_engine
from scripts.opening import SAMPLE, prepare, stage


def sample() -> dict[str, Any]:
    return dict(json.loads(SAMPLE.read_text()))


def test_duplicate_report() -> None:
    batch = sample()
    batch["users"][1]["email"] = " MANAGER@example.invalid "
    batch["stock"].append(batch["stock"][0])
    with pytest.raises(
        ValueError, match="users email rows 1 and 2, stock outlet/batch rows 1 and 2"
    ):
        prepare(batch)


@pytest.mark.parametrize(
    ("table", "field", "value", "message"),
    [
        ("users", "email", "private@example.com", "pseudonymous"),
        ("grants", "expires", "2025-12-31", "expired"),
        ("balances", "credit_cents", 2.5, "integer"),
        ("stock", "units", True, "integer"),
        ("users", "password", "invalid", "fields"),
    ],
)
def test_source_rejection(table: str, field: str, value: Any, message: str) -> None:
    batch = sample()
    batch[table][0][field] = value
    with pytest.raises(ValueError, match=message):
        prepare(batch)


def test_opening_integrity() -> None:
    engine = build_engine(Settings())
    with engine.connect() as db:
        batch = sample()
        assert stage(db, batch) == batch["controls"]
        db.rollback()
        assert db.scalar(text("SELECT to_regnamespace('opening_check') IS NULL"))
        for table, field, value in [
            ("stock", "outlet", "sample-west"),
            ("grants", "user_id", "missing"),
            ("partners", "user_id", "missing"),
            ("lots", "supplier", "missing"),
            ("stock", "sku", "missing"),
            ("stock", "reserved", 13),
        ]:
            batch = sample()
            batch[table][0][field] = value
            with pytest.raises(IntegrityError):
                stage(db, batch)
            db.rollback()
        for table, field, value, message in [
            ("stock", "units", 25, "mass"),
            ("lots", "product", "pepper", "products differ"),
            ("balances", "debit_cents", 1, "Unbalanced"),
            ("stock", "units", 11, "control totals"),
        ]:
            batch = sample()
            batch[table][0][field] = value
            with pytest.raises(ValueError, match=message):
                stage(db, batch)
            db.rollback()
        assert db.scalar(text("SELECT to_regnamespace('opening_check') IS NULL"))
    engine.dispose()


def test_acceptance_index() -> None:
    import csv
    from collections import Counter
    from pathlib import Path

    def index(file: str) -> dict[str, dict[str, str]]:
        with Path("resource", file).open() as source:
            records = list(csv.DictReader(source))
        assert len(records) == len({r["ID"] for r in records}) == 391
        return {r["ID"]: r for r in records}

    evidence = index("acceptance-evidence.csv")
    screens = index("backend-by-screen.csv")
    assert evidence.keys() == screens.keys()
    assert (
        Counter(r["Technical sign-off scope"] for r in evidence.values())[
            "Local review and API draft SQL"
        ]
        == 310
    )
    for code, row in evidence.items():
        assert row["Requirement"] == screens[code]["Screen"]
        assert row["Expected SQL or UI result"] and row["Original scenario"]
        for location in row["Evidence"].split(" + "):
            if location.startswith("backend/"):
                assert Path(location.removeprefix("backend/")).is_file()
        if screens[code]["Draft SQL"]:
            assert code in row["Expected SQL or UI result"]

    from screen_proofs import CHECKS

    checked = {code for cases in CHECKS.values() for code in cases}
    assert checked == {
        code
        for code, row in evidence.items()
        if row["Technical sign-off scope"] == "Browser and SQL checkpoint"
    }
    for code in checked:
        modes = [mode for mode, cases in CHECKS.items() if code in cases]
        assert evidence[code]["Technical result"] == "Passed · " + ", ".join(modes)
        assert "backend/tests/screen_proofs.py" in evidence[code]["Evidence"].split(
            " + "
        )
