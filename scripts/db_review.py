"""Count records without reading values. Never authorize a release or data deletion."""

import argparse
import json
from pathlib import Path
from typing import Literal, Self

from alembic.script import ScriptDirectory
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator
from sqlalchemy import Connection, Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.core.config import Settings
from app.db.database import Base, build_engine
from app.main import create_app as _routes  # noqa: F401  (register application models)


class DatabasePlan(BaseModel):
    """Non-secret design review only. Never used to open a connection."""

    model_config = ConfigDict(extra="forbid", strict=True)
    postgres_major: Literal[17]
    runtime_role: str = Field(pattern=r"^[a-z][a-z0-9_]{0,62}$")
    migration_role: str = Field(pattern=r"^[a-z][a-z0-9_]{0,62}$")
    sslmode: Literal["verify-full"]
    trusted_ca: Literal[True]
    private_network: Literal[True]
    automatic_backups: Literal[True]
    restore_tested: Literal[True]
    secrets_external: Literal[True]
    schema_revision: str

    @model_validator(mode="after")
    def restrictions(self) -> Self:
        if self.runtime_role == self.migration_role or self.runtime_role == "postgres":
            raise ValueError("Separate runtime and migration privileges")
        if self.schema_revision != head():
            raise ValueError("Check the current migration head")
        return self


def head() -> str:
    revision = ScriptDirectory("migrations").get_current_head()
    if not revision:
        raise ValueError("No migration head")
    return revision


def check_role(conn: Connection) -> bool:
    return bool(
        conn.scalar(
            text("""
        SELECT NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication
          OR rolbypassrls OR has_schema_privilege('public','CREATE')
          OR has_database_privilege(current_database(),'CREATE')
          OR has_table_privilege('public.alembic_version','INSERT,UPDATE,DELETE,TRUNCATE')
          OR EXISTS (SELECT FROM pg_tables WHERE schemaname='public'
                     AND pg_has_role(tableowner, 'MEMBER')))
        FROM pg_roles WHERE rolname=current_user
    """)
        )
    )


def inventory(engine: Engine) -> dict[str, object]:
    with engine.connect() as conn:
        conn.exec_driver_sql(
            "SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"
        )
        conn.exec_driver_sql("SET LOCAL statement_timeout = '5s'")
        conn.exec_driver_sql("SET LOCAL lock_timeout = '1s'")
        if conn.exec_driver_sql("SHOW transaction_read_only").scalar_one() != "on":
            raise ValueError("Read-only transaction required")
        if conn.exec_driver_sql(
            "SELECT version_num FROM public.alembic_version"
        ).scalars().all() != [head()]:
            raise ValueError("Unexpected schema revision")
        tables = set(
            conn.exec_driver_sql(
                "SELECT tablename FROM pg_tables WHERE schemaname='public'"
            ).scalars()
        )
        if tables != set(Base.metadata.tables) | {"alembic_version"}:
            raise ValueError("Unexpected table set")
        counts = {
            name: conn.exec_driver_sql(
                "SELECT count(*) FROM public."
                + conn.dialect.identifier_preparer.quote(name)
            ).scalar_one()
            for name in sorted(Base.metadata.tables)
        }
        return {
            "schema": head(),
            "tables": len(counts),
            "rows": counts,
            "runtime_role_check": check_role(conn),
            "server_major": int(
                conn.exec_driver_sql("SHOW server_version_num").scalar_one()
            )
            // 10000,
            "transport_tls": bool(
                conn.scalar(
                    text("SELECT ssl FROM pg_stat_ssl WHERE pid=pg_backend_pid()")
                )
            ),
            "release_authorized": False,
        }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument(
        "--plan",
        type=Path,
        help="Offline JSON review, no passwords or connection strings",
    )
    mode.add_argument(
        "--fixture", action="store_true", help="Disposable Stage G Docker runtime only"
    )
    args = parser.parse_args()
    if args.plan:
        try:
            DatabasePlan.model_validate_json(args.plan.read_bytes())
        except OSError, ValidationError, ValueError:
            print("Plan rejected. Check the template, roles and migration head.")
            return 1
        print("Offline plan matches the design. No target inspected. Release on hold.")
        return 0
    config = Settings()
    if (
        config.deployment,
        config.postgres_host,
        config.postgres_db,
        config.postgres_user,
    ) != ("staging", "db", "bimketha_stage", "bimketha_api"):
        raise ValueError("Expected isolated staging configuration")
    engine = build_engine(config)
    try:
        report = inventory(engine)
        print(json.dumps(report, sort_keys=True))
        return 0 if report["runtime_role_check"] and report["server_major"] == 17 else 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SQLAlchemyError, ValueError:
        raise SystemExit(
            "Database review failed. Check fixture, schema and role."
        ) from None
