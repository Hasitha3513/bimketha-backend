from sqlalchemy import Engine, text
from sqlalchemy.exc import SQLAlchemyError


def is_ready(engine: Engine, head: str) -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(text("SET LOCAL statement_timeout = '2s'"))
            return conn.execute(
                text("SELECT version_num FROM alembic_version")
            ).scalars().all() == [head]
    except SQLAlchemyError:
        return False
