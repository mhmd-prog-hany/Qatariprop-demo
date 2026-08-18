"""
infrastructure/database/models/user_model.py
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from infrastructure.database.models.property_model import PropertyORM
    from infrastructure.database.models.tenant_model import TenantORM

from infrastructure.database.base import Base


class UserORM(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(200), nullable=False)
    full_name_ar: Mapped[str] = mapped_column(String(200), default="")
    role: Mapped[str] = mapped_column(String(20), nullable=False, default="owner")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="active")
    phone: Mapped[str] = mapped_column(String(30), default="")
    national_id: Mapped[str] = mapped_column(String(30), default="")
    nationality: Mapped[str] = mapped_column(String(10), default="")
    profile_photo: Mapped[str] = mapped_column(String(500), default="")
    preferred_language: Mapped[str] = mapped_column(String(5), default="ar")
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    properties: Mapped[list[PropertyORM]] = relationship(
        "PropertyORM", back_populates="owner", lazy="select",
        foreign_keys="PropertyORM.owner_id",
    )
    managed_tenants: Mapped[list[TenantORM]] = relationship(
        "TenantORM", back_populates="owner", lazy="select",
        foreign_keys="TenantORM.owner_id",
    )

    def __repr__(self) -> str:
        return f"<UserORM id={self.id} username={self.username!r} role={self.role!r}>"
