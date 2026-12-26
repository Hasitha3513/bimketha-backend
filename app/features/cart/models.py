from uuid import UUID

from sqlalchemy import ForeignKey
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Cart(Base):
    __tablename__ = "shopping_carts"
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    outlet: Mapped[str] = mapped_column(primary_key=True)
    version: Mapped[int]
    items: Mapped[list[dict[str, str | int]]] = mapped_column(JSONB)


class Merge(Base):
    __tablename__ = "cart_merges"
    key: Mapped[UUID] = mapped_column(primary_key=True)
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    outlet: Mapped[str]
    items: Mapped[list[dict[str, str | int]]] = mapped_column(JSONB)
