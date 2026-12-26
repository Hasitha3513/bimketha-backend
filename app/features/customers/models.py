from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.database import Base


class Address(Base):
    __tablename__ = "customer_addresses"
    __table_args__ = (UniqueConstraint("owner", "key"),)
    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    key: Mapped[UUID]
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"))
    recipient: Mapped[str]
    phone: Mapped[str]
    address: Mapped[str]
    version: Mapped[int] = mapped_column(default=1)
    archived: Mapped[bool] = mapped_column(default=False)


class Saved(Base):
    __tablename__ = "saved_packs"
    owner: Mapped[UUID] = mapped_column(ForeignKey("accounts.id"), primary_key=True)
    outlet: Mapped[str] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(primary_key=True)
    sku: Mapped[str] = mapped_column(primary_key=True)
