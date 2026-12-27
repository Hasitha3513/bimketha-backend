"""Validate a pseudonymous opening snapshot. Normal runs always roll back."""

import argparse
import json
from datetime import date
from pathlib import Path
from typing import Any

from sqlalchemy import Connection, text
from sqlalchemy.exc import DBAPIError

from app.core.config import Settings
from app.db.database import build_engine

SAMPLE = Path("resource/opening-sample.json")
KEYS = {
    "outlets": "code",
    "users": "id email",
    "grants": "outlet user_id role expires",
    "partners": "outlet user_id kind",
    "suppliers": "outlet id name",
    "packs": "outlet sku product grams",
    "lots": "outlet id supplier product grams expiry",
    "stock": "outlet batch lot sku units reserved",
    "balances": "outlet account debit_cents credit_cents",
}
NUMERIC = {"grams", "units", "reserved", "debit_cents", "credit_cents"}


def prepare(data: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    if set(data) != set(KEYS) | {"controls", "cutoff"}:
        raise ValueError("Unexpected snapshot layout")
    cutoff = date.fromisoformat(data["cutoff"])
    result = {}
    duplicates = []
    for table, columns in KEYS.items():
        rows = []
        seen: dict[tuple[Any, ...], int] = {}
        for i, raw in enumerate(data[table], 1):
            if set(raw) != set(columns.split()):
                raise ValueError(f"{table} row {i} fields")
            row: dict[str, Any] = {}
            for name, value in raw.items():
                if name in NUMERIC:
                    if type(value) is not int:
                        raise ValueError(f"{table} row {i} expected integer")
                else:
                    if (
                        not isinstance(value, str)
                        or not value.strip()
                        or len(value) > 254
                    ):
                        raise ValueError(f"{table} row {i} invalid string")
                    value = value.strip().casefold()
                    if name == "email" and not value.endswith("@example.invalid"):
                        raise ValueError("Use pseudonymous email aliases")
                    if (
                        name in ("expiry", "expires")
                        and date.fromisoformat(value) <= cutoff
                    ):
                        raise ValueError(f"{table} row {i} expired at cutoff")
                row[name] = value
            size = {"outlets": 1, "users": 1, "partners": 3}.get(table, 2)
            keys = [tuple(columns.split()[:size])]
            if table == "stock":
                keys.append(("batch",))
            if table == "users":
                keys.append(("email",))
            if table == "suppliers":
                keys.append(("outlet", "name"))
            for fields in keys:
                key = (fields, *(row[k] for k in fields))
                if key in seen:
                    duplicates.append(
                        f"{table} {'/'.join(fields)} rows {seen[key]} and {i}"
                    )
                seen[key] = i
            rows.append(row)
        result[table] = rows
    if duplicates:
        raise ValueError("Duplicates · " + ", ".join(duplicates))
    if not result["outlets"]:
        raise ValueError("No outlet scope")
    return result


def stage(db: Connection, data: dict[str, Any]) -> dict[str, Any]:
    rows = prepare(data)
    for statement in Path("scripts/opening.sql").read_text().split(";"):
        if statement.strip():
            db.exec_driver_sql(statement)
    for name, fields in KEYS.items():
        if rows[name]:
            binds = ",".join(":" + key for key in fields.split())
            db.execute(
                text(f"INSERT INTO opening_check.{name} VALUES ({binds})"), rows[name]
            )
    return reconcile(db, data["controls"])


def reconcile(db: Connection, controls: dict[str, Any]) -> dict[str, Any]:
    db.exec_driver_sql("SET LOCAL search_path = opening_check, pg_catalog")
    counts = {
        table: db.scalar(text(f"SELECT count(*) FROM opening_check.{table}"))
        for table in KEYS
    }
    if db.scalar(
        text("""SELECT EXISTS (
        SELECT 1 FROM lots l JOIN stock s ON s.outlet=l.outlet AND s.lot=l.id
        JOIN packs p ON p.outlet=s.outlet AND p.sku=s.sku WHERE p.product<>l.product)""")
    ):
        raise ValueError("Lot and finished pack products differ")
    if db.scalar(
        text("""SELECT EXISTS (
    SELECT 1 FROM lots l JOIN stock s ON s.outlet=l.outlet AND s.lot=l.id
    JOIN packs p ON p.outlet=s.outlet AND p.sku=s.sku
    GROUP BY l.outlet,l.id,l.grams HAVING sum(s.units::bigint*p.grams)>l.grams)""")
    ):
        raise ValueError("Packed mass exceeds source lot")
    totals = {}
    for row in db.execute(
        text("""SELECT o.code,
        coalesce(l.grams,0),coalesce(s.packed,0),coalesce(s.units,0),coalesce(s.reserved,0),
        coalesce(b.dr,0),coalesce(b.cr,0)
        FROM outlets o LEFT JOIN (SELECT outlet,sum(grams) grams FROM lots GROUP BY outlet) l ON l.outlet=o.code
        LEFT JOIN (SELECT outlet,sum(units::bigint*grams) packed,sum(units) units,sum(reserved) reserved
        FROM stock JOIN packs USING(outlet,sku) GROUP BY outlet) s ON s.outlet=o.code
        LEFT JOIN (SELECT outlet,sum(debit_cents) dr,sum(credit_cents) cr FROM balances GROUP BY outlet) b ON b.outlet=o.code""")
    ):
        if row[-1] != row[-2]:
            raise ValueError("Unbalanced outlet")
        totals[row[0]] = [int(x) for x in row[1:]]
    actual = {"counts": counts, "outlets": totals}
    if (
        not isinstance(controls, dict)
        or set(controls) != {"counts", "outlets"}
        or not isinstance(controls["counts"], dict)
        or not isinstance(controls["outlets"], dict)
        or any(type(n) is not int for n in controls["counts"].values())
        or any(
            not isinstance(v, list) or any(type(n) is not int for n in v)
            for v in controls["outlets"].values()
        )
        or actual != controls
    ):
        raise ValueError("Opening control totals differ")
    return actual


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path, nargs="?", default=SAMPLE)
    parser.add_argument("--drill", choices=["seed", "verify"])
    args = parser.parse_args()
    config = Settings()
    if config.deployment != "sandbox" or config.postgres_host != "127.0.0.1":
        raise SystemExit("Local sandbox only")
    if args.drill and (
        args.source != SAMPLE or config.postgres_db != "opening_" + args.drill
    ):
        raise SystemExit(
            "Drill requires the fixed sample and a dedicated drill database"
        )
    data = json.loads(args.source.read_text())
    with build_engine(config).connect() as db:
        try:
            report = (
                reconcile(db, data["controls"])
                if args.drill == "verify"
                else stage(db, data)
            )
        except DBAPIError as exc:
            raise SystemExit(
                "Staging rejected · " + str(getattr(exc.orig, "sqlstate", None))
            ) from None
        except (ValueError, TypeError, KeyError) as exc:
            raise SystemExit(str(exc)) from None
        if args.drill == "seed":
            db.commit()
        else:
            db.rollback()
        print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    main()
