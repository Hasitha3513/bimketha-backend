from alembic import context

from app.core.config import Settings
from app.db.database import Base, build_engine
from app.features.cart import models as cart_models  # noqa: F401
from app.features.catalog import models as catalog_models  # noqa: F401
from app.features.commercial import models as commercial_models  # noqa: F401
from app.features.customers import models as customers_models  # noqa: F401
from app.features.delivery import models as delivery_models  # noqa: F401
from app.features.engagement import models as engagement_models  # noqa: F401
from app.features.finance import models as finance_models  # noqa: F401
from app.features.governance import models as governance_models  # noqa: F401
from app.features.identity import models as identity_models  # noqa: F401
from app.features.inventory import models as inventory_models  # noqa: F401
from app.features.operations import models as operations_models  # noqa: F401
from app.features.orders import models as order_models  # noqa: F401
from app.features.packaging import models as packaging_models  # noqa: F401
from app.features.partners import models as partner_models  # noqa: F401
from app.features.payments import models as payment_models  # noqa: F401
from app.features.pos import models as pos_models  # noqa: F401
from app.features.promotions import models as promos_models  # noqa: F401
from app.features.records import models as record_models  # noqa: F401
from app.features.warehouse import models as warehouse_models  # noqa: F401

settings = Settings()
if context.is_offline_mode():
    context.configure(
        url=settings.database_url, target_metadata=Base.metadata, literal_binds=True
    )
    with context.begin_transaction():
        context.run_migrations()
else:
    engine = build_engine(settings)
    try:
        with engine.connect() as connection:
            context.configure(connection=connection, target_metadata=Base.metadata)
            with context.begin_transaction():
                context.run_migrations()
    finally:
        engine.dispose()
