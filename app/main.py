from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from alembic.script import ScriptDirectory
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import Settings
from app.core.errors import ErrorResponse, install_handlers
from app.db.database import build_engine
from app.features.cart.router import router as cart
from app.features.catalog.legacy import router as legacy
from app.features.catalog.router import router as catalog
from app.features.commercial.router import router as commercial
from app.features.customers.router import router as customers
from app.features.delivery.router import router as delivery
from app.features.engagement.router import router as engagement
from app.features.finance.router import router as finance
from app.features.governance.router import router as governance
from app.features.health.router import router
from app.features.health.service import rules_ready
from app.features.identity.dependencies import guard
from app.features.identity.router import router as identity
from app.features.inventory.router import router as inventory
from app.features.operations.router import router as operations
from app.features.orders.router import router as orders
from app.features.packaging.router import public as passport
from app.features.packaging.router import router as packaging
from app.features.partners.router import router as partners
from app.features.payments.router import provider
from app.features.payments.router import router as payments
from app.features.pos.router import router as pos
from app.features.records.observations import bridge
from app.features.records.router import router as records
from app.features.warehouse.router import router as warehouse


def create_app(settings: Settings | None = None) -> FastAPI:
    config = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        scripts = ScriptDirectory(
            str(Path(__file__).resolve().parents[1] / "migrations")
        )
        app.state.rules_ready = rules_ready()
        app.state.head = scripts.get_current_head()
        engine = build_engine(config)
        app.state.engine = engine
        try:
            yield
        finally:
            engine.dispose()

    app = FastAPI(title="BIMKETHA API", version="0.53.0", lifespan=lifespan)
    install_handlers(app)
    app.state.config = config
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[config.browser_origin],
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "X-Bimketha-CSRF"],
    )
    for feature in (
        identity,
        governance,
        commercial,
        catalog,
        warehouse,
        packaging,
        inventory,
        passport,
        customers,
        cart,
        operations,
        orders,
        payments,
        finance,
        delivery,
        pos,
        partners,
        records,
        engagement,
    ):
        app.include_router(
            feature,
            prefix="/api/v1",
            dependencies=[Depends(guard)],
            responses={
                status: {"model": ErrorResponse}
                for status in (401, 403, 404, 409, 422, 429, 503)
            },
        )
    app.include_router(bridge, prefix="/api/v1")
    app.include_router(provider, prefix="/api/v1")
    app.include_router(router)
    app.include_router(legacy)
    return app
