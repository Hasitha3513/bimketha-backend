from fastapi import HTTPException
from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError

from app.features.records.policy import evaluate


def is_ready(engine: Engine, head: str) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SET LOCAL statement_timeout = '2s'"))
            return conn.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalars().all() == [head]
    except SQLAlchemyError:
        return False


def rules_ready() -> bool:
    """Exercise the pinned policy runtime without a browser or a database."""
    try:
        result = evaluate([("UX-05-002", ["Check", "TEST01", "", "", "TEST01"], None)])
        return bool(result and result[0] and result[0].get("allowed"))
    except HTTPException:
        return False
