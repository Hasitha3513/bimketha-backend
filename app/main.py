from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic.script import ScriptDirectory
from fastapi import FastAPI

from app.core.config import Settings
from app.core.errors import install_handlers
from app.db.database import build_engine
from app.features.health.router import router


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        scripts = ScriptDirectory(
            str(Path(__file__).resolve().parents[1] / "migrations")
        )
        app.state.head = scripts.get_current_head()
        engine = build_engine(config)
        app.state.engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="BIMKETHA API", version="0.1.0", lifespan=lifespan)
    install_handlers(app)
    app.include_router(router)
    return app
