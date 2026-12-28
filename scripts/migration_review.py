"""Stage K. No live imports, cleanup commands or release authority."""

import argparse
import csv
import json
from io import StringIO
from pathlib import Path
from typing import Any

from sqlalchemy import Engine
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.database import build_engine
from app.features.catalog.import_schemas import ImportFile
from app.features.catalog.imports import parse
from scripts.db_review import inventory
from scripts.opening import prepare, stage

ROOT = Path("resource")
HOLD = {"release_authorized": False, "deletions": 0, "imported": 0}


def unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    if len(dict(pairs)) != len(pairs):
        raise ValueError("Duplicate opening field")
    return dict(pairs)


def catalog(
    source: str, *, fixture: bool = False, controls: str | None = None
) -> dict[str, tuple[str, int]]:
    preview = parse(ImportFile(csv_text=source))
    if preview.errors:
        raise ValueError("; ".join(preview.errors[:5]))
    expected = {}
    if controls is not None:
        reader = csv.reader(StringIO(controls.removeprefix("\ufeff")), strict=True)
        if next(reader, None) != ["sku", "slug", "category", "size", "unit", "price"]:
            raise ValueError("Unexpected controls header")
        for line, control in enumerate(reader, 2):
            if len(control) != 6 or control[0] in expected or line > 101:
                raise ValueError(f"Invalid control row {line}")
            expected[control[0]] = control[1:]
    products = {}
    for row in preview.rows:
        pack = row.draft.packs[0]
        if not fixture and pack.sku.startswith(("TEST-", "DEMO-")):
            raise ValueError(f"Line {row.line} uses a reserved rehearsal SKU")
        if controls is not None and expected.pop(pack.sku, None) != [
            row.slug,
            row.draft.category,
            str(pack.size),
            pack.unit,
            str(int(pack.price)),
        ]:
            raise ValueError(f"Line {row.line} differs from catalog controls")
        factor = {"g": 1, "kg": 1000}.get(pack.unit, 0)
        products[pack.sku.casefold()] = (row.slug, pack.size * factor)
    if expected:
        raise ValueError("Catalog is missing expected SKUs")
    return products


def reconcile_packs(
    products: dict[str, tuple[str, int]], data: dict[str, Any], outlet: str
) -> int:
    rows = prepare(data)
    packs = rows["packs"]
    if not packs or any(p["outlet"] != outlet for p in packs):
        raise ValueError("Expected opening packs for exactly the selected outlet")
    for i, pack in enumerate(packs, 1):
        match = products.get(pack["sku"])
        if not match or match[1] <= 0 or match != (pack["product"], pack["grams"]):
            raise ValueError(f"Pack {i} requires a matching catalog SKU, slug and mass")
    return len(packs)


def rehearsal(
    engine: Engine,
    products: dict[str, tuple[str, int]],
    data: dict[str, Any],
    outlet: str,
) -> dict[str, Any]:
    matched = reconcile_packs(products, data, outlet)
    with engine.connect() as db:
        try:
            controls = stage(db, data)
        finally:
            db.rollback()
        if (
            db.exec_driver_sql("SELECT to_regnamespace('opening_check')").scalar()
            is not None
        ):
            raise ValueError("Unexpected staging schema")
    return {
        **HOLD,
        "matched_packs": matched,
        "catalog_only": len(products) - matched,
        "outlets_checked": len(controls["outlets"]),
        "opening_rows": sum(controls["counts"].values()),
        "rolled_back": True,
    }


def cleanup_review(engine: Engine, *, fresh: bool = False) -> dict[str, Any]:
    snapshot = inventory(engine)
    rows = snapshot["rows"]
    if not isinstance(rows, dict) or not rows or snapshot["server_major"] != 17:
        raise ValueError("Expected PostgreSQL 17 application inventory")
    total = sum(rows.values())
    if fresh and total:
        raise ValueError("Fresh initialization contains application rows")
    return {
        **HOLD,
        "revision": snapshot["schema"],
        "tables": len(rows),
        "held_rows": total,
        "nonempty_tables": sum(n > 0 for n in rows.values()),
        "disposition": "hold for provenance review" if total else "empty snapshot",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--catalog", type=Path, help="Offline candidate CSV validation")
    mode.add_argument("--synthetic", action="store_true")
    mode.add_argument("--fresh", action="store_true")
    mode.add_argument("--cleanup-review", action="store_true")
    parser.add_argument(
        "--opening", type=Path, help="Pseudonymous rehearsal JSON for one catalog"
    )
    parser.add_argument("--outlet")
    parser.add_argument(
        "--controls",
        type=Path,
        help="Independently prepared SKU, pack and price checks",
    )
    args = parser.parse_args()
    if args.controls and not args.catalog:
        parser.error("--controls requires --catalog")
    if args.opening and not args.controls:
        parser.error("Pair an opening snapshot with independent --controls")
    if (args.opening or args.outlet is not None) and not (
        args.catalog and args.opening and args.outlet
    ):
        parser.error(
            "Use --catalog, --opening and --outlet together for a paired check"
        )
    try:
        if args.catalog or args.synthetic:
            source = args.catalog or ROOT / "catalog-synthetic.csv"
            reference = (
                ROOT / "catalog-controls-synthetic.csv"
                if args.synthetic
                else args.controls
            )
            products = catalog(
                source.read_text(encoding="utf-8"),
                fixture=args.synthetic,
                controls=reference.read_text(encoding="utf-8") if reference else None,
            )
            if args.catalog and not args.opening:
                print(
                    json.dumps(
                        {
                            **HOLD,
                            "offline_catalog_rows": len(products),
                            "controls_checked": bool(reference),
                        }
                    )
                )
                return
            opening = args.opening or ROOT / "opening-catalog-synthetic.json"
            data = json.loads(
                opening.read_text(encoding="utf-8"), object_pairs_hook=unique_keys
            )
        config = Settings()
        if config.deployment != "sandbox" or config.postgres_host != "127.0.0.1":
            raise ValueError("Local sandbox required")
        engine = build_engine(config)
        try:
            if args.catalog or args.synthetic:
                result = rehearsal(engine, products, data, args.outlet or "sample-hq")
            else:
                result = cleanup_review(engine, fresh=args.fresh)
            print(json.dumps(result, sort_keys=True))
        finally:
            engine.dispose()
    except (
        csv.Error,
        SQLAlchemyError,
        OSError,
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
    ):
        raise SystemExit(
            "Review rejected. Check local scope, input format, pack mapping and controls. No release authorized."
        ) from None


if __name__ == "__main__":
    main()
