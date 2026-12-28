import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import Engine, event, text
from sqlalchemy.exc import IntegrityError
from test_catalog import Shop
from test_catalog import shop as shop  # noqa: PLC0414

from app.core.config import Settings
from app.db.database import build_engine
from scripts.migration_review import catalog, cleanup_review, reconcile_packs, rehearsal

ROOT = Path("resource")
CSV = (ROOT / "catalog-synthetic.csv").read_text()
SNAPSHOT = json.loads((ROOT / "opening-catalog-synthetic.json").read_text())
PRODUCTS = catalog(CSV, fixture=True)


def test_catalog_separation() -> None:
    with pytest.raises(ValueError, match="reserved"):
        catalog(CSV)
    with pytest.raises(ValueError, match="header"):
        catalog((ROOT / "stage-k-demo.csv").read_text())
    candidate = CSV.replace("TEST-", "NEW-")
    assert catalog(candidate)["new-tea100"] == ("ceylon-black", 100)
    with pytest.raises(ValueError, match="duplicate"):
        catalog(candidate.replace("NEW-PEPPER100", "NEW-TEA100"))
    with pytest.raises(ValueError, match="invalid"):
        catalog(candidate.replace(",1250,", ",-1,"))
    assert catalog(candidate.replace(",100,g,", ",1,kg,"))["new-tea100"][1] == 1000


@pytest.mark.parametrize(
    ("field", "value"),
    [("product", "other"), ("sku", "other"), ("grams", 101), ("outlet", "sample-west")],
)
def test_pack_controls(field: str, value: Any) -> None:
    data = deepcopy(SNAPSHOT)
    data["packs"][0][field] = value
    with pytest.raises(ValueError):
        reconcile_packs(PRODUCTS, data, "sample-hq")
    with pytest.raises(ValueError):
        reconcile_packs(
            catalog(CSV.replace(",100,g,", ",100,ml,"), fixture=True),
            SNAPSHOT,
            "sample-hq",
        )


def test_rehearsal_preserves_application_data() -> None:
    engine = build_engine(Settings())
    try:
        before = cleanup_review(engine)
        result = rehearsal(engine, PRODUCTS, SNAPSHOT, "sample-hq")
        assert result["matched_packs"] == result["catalog_only"] == 1
        assert result["opening_rows"] == 12 and result["rolled_back"]
        for table, key, n in [
            ("stock", "reserved", 13),
            ("stock", "units", 21),
            ("balances", "credit_cents", 10),
            ("balances", "debit_cents", 0),
        ]:
            data = deepcopy(SNAPSHOT)
            data[table][-1 if key == "credit_cents" else 0][key] = n
            with pytest.raises((ValueError, IntegrityError)):
                rehearsal(engine, PRODUCTS, data, "sample-hq")
        assert before == cleanup_review(engine)
        with engine.connect() as db:
            assert db.scalar(text("SELECT to_regnamespace('opening_check') IS NULL"))
    finally:
        engine.dispose()


def test_cleanup_holds_populated_fixture(shop: Shop) -> None:
    engine: Engine = shop.c.app.state.engine  # type: ignore[attr-defined]
    sql: list[str] = []

    def inspect_sql(*args: Any) -> None:
        sql.append(args[2].strip())

    event.listen(engine, "before_cursor_execute", inspect_sql)
    try:
        result = cleanup_review(engine)
        assert (
            result["held_rows"] > 0 and result["deletions"] == result["imported"] == 0
        )
        assert not result["release_authorized"]
        with pytest.raises(ValueError, match="contains application rows"):
            cleanup_review(engine, fresh=True)
        assert sql[0].endswith("READ ONLY")
        assert all(
            statement.startswith(("SET ", "SELECT ", "SHOW ")) for statement in sql
        )
    finally:
        event.remove(engine, "before_cursor_execute", inspect_sql)


def test_independent_catalog_controls() -> None:
    actual = CSV.replace("TEST-", "NEW-")
    controls = (
        (ROOT / "catalog-controls-synthetic.csv").read_text().replace("TEST-", "NEW-")
    )
    header = (ROOT / "catalog-controls-template.csv").read_text()
    assert controls.startswith(header)
    assert len(catalog(actual, controls=controls)) == 2
    for changed in [
        controls.replace("1250", "1251"),
        controls.replace("100,g", "1,kg"),
        controls.replace("tea,100", "other,100"),
        controls.replace("NEW-TEA100", "UNKNOWN"),
        controls + controls.splitlines()[1],
        header,
        controls + "UNKNOWN,new,tea,1,g,400",
    ]:
        with pytest.raises(ValueError):
            catalog(actual, controls=changed)
