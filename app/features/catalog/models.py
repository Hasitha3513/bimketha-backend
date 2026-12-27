from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Numeric,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Category(Base):
    __tablename__ = "catalog_categories"
    id: Mapped[UUID] = mapped_column(unique=True, default=uuid4)
    outlet: Mapped[str] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(primary_key=True)
    name: Mapped[dict[str, str]] = mapped_column(JSONB)
    enabled: Mapped[bool]
    version: Mapped[int]


class Product(Base):
    __tablename__ = "catalog_products"
    __table_args__ = (
        UniqueConstraint("outlet", "slug"),
        UniqueConstraint("outlet", "id"),
        *(
            ForeignKeyConstraint(
                ["id", pointer],
                ["catalog_revisions.product", "catalog_revisions.id"],
                name="fk_product_" + pointer,
                use_alter=True,
                deferrable=True,
                initially="DEFERRED",
            )
            for pointer in ("draft", "published")
        ),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    slug: Mapped[str]
    version: Mapped[int]
    draft: Mapped[UUID]
    published: Mapped[UUID | None]


class Revision(Base):
    __tablename__ = "catalog_revisions"
    __table_args__ = (
        ForeignKeyConstraint(
            ["outlet", "category"],
            ["catalog_categories.outlet", "catalog_categories.slug"],
        ),
        ForeignKeyConstraint(
            ["outlet", "product"], ["catalog_products.outlet", "catalog_products.id"]
        ),
        UniqueConstraint("product", "version"),
        UniqueConstraint("product", "id"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    product: Mapped[UUID]
    outlet: Mapped[str]
    version: Mapped[int]
    category: Mapped[str]
    name: Mapped[dict[str, str]] = mapped_column(JSONB)
    description: Mapped[dict[str, str]] = mapped_column(JSONB)
    media: Mapped[list[str]] = mapped_column(JSONB)
    starts: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    ends: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    search_text: Mapped[str]


class Pack(Base):
    __tablename__ = "catalog_packs"
    __table_args__ = (
        CheckConstraint("price > 0"),
        UniqueConstraint("revision", "position"),
    )
    revision: Mapped[UUID] = mapped_column(
        ForeignKey("catalog_revisions.id"), primary_key=True
    )
    sku: Mapped[str] = mapped_column(primary_key=True)
    position: Mapped[int]
    size: Mapped[int]
    unit: Mapped[str]
    price: Mapped[Decimal] = mapped_column(Numeric(12, 0))
    offers: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)


class CatalogImportEvent(Base):
    __tablename__ = "catalog_import_events"
    __table_args__ = (
        UniqueConstraint("actor", "key"),
        UniqueConstraint("batch", "version"),
    )
    id: Mapped[UUID] = mapped_column(primary_key=True)
    batch: Mapped[UUID]
    outlet: Mapped[str] = mapped_column(index=True)
    version: Mapped[int]
    actor: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    grant_id: Mapped[UUID]
    key: Mapped[UUID]
    action: Mapped[str]
    reason: Mapped[str]
    payload: Mapped[dict[str, Any]] = mapped_column(JSONB)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Asset(Base):
    __tablename__ = "catalog_assets"
    __table_args__ = (UniqueConstraint("outlet", "digest"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    outlet: Mapped[str]
    digest: Mapped[str]
    content: Mapped[bytes]
    created: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Alias(Base):
    __tablename__ = "catalog_aliases"
    __table_args__ = (
        ForeignKeyConstraint(
            ["outlet", "product"], ["catalog_products.outlet", "catalog_products.id"]
        ),
    )
    outlet: Mapped[str] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(primary_key=True)
    product: Mapped[UUID]
