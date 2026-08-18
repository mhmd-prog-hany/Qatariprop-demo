"""
infrastructure/database/models/tenant_model.py
Multi-tenant: owner_id links each tenant to the property owner who registered them.
"""
from __future__ import annotations

from datetime import UTC, date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from infrastructure.database.models.contract_model import ContractORM
    from infrastructure.database.models.payment_model import PaymentORM
    from infrastructure.database.models.user_model import UserORM

from infrastructure.database.base import Base


class TenantORM(Base):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    #  Multi-tenancy: which owner registered this tenant 
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )

    user_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("users.id"), nullable=True)
    reference_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)
    first_name_ar: Mapped[str] = mapped_column(String(100), default="")
    last_name_ar: Mapped[str] = mapped_column(String(100), default="")
    national_id: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    nationality: Mapped[str] = mapped_column(String(10), default="QA")
    date_of_birth: Mapped[date | None] = mapped_column(Date, nullable=True)
    gender: Mapped[str] = mapped_column(String(5), default="")
    occupation: Mapped[str] = mapped_column(String(200), default="")
    employer_name: Mapped[str] = mapped_column(String(200), default="")

    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    email: Mapped[str] = mapped_column(String(200), default="")
    whatsapp: Mapped[str] = mapped_column(String(30), default="")
    phone_alt: Mapped[str] = mapped_column(String(30), default="")

    is_corporate: Mapped[bool] = mapped_column(Boolean, default=False)
    company_name: Mapped[str] = mapped_column(String(300), default="")
    company_name_ar: Mapped[str] = mapped_column(String(300), default="")
    commercial_registration: Mapped[str] = mapped_column(String(100), default="")

    id_document_path: Mapped[str] = mapped_column(String(500), default="")
    id_expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    profile_photo: Mapped[str] = mapped_column(String(500), default="")

    emergency_name: Mapped[str] = mapped_column(String(200), default="")
    emergency_relationship: Mapped[str] = mapped_column(String(100), default="")
    emergency_phone: Mapped[str] = mapped_column(String(30), default="")

    notes: Mapped[str] = mapped_column(Text, default="")
    is_blacklisted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    blacklist_reason: Mapped[str] = mapped_column(Text, default="")
    blacklisted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    owner: Mapped[UserORM] = relationship("UserORM", foreign_keys=[owner_id], back_populates="managed_tenants")
    contracts: Mapped[list[ContractORM]] = relationship("ContractORM", back_populates="tenant", lazy="select")
    payments: Mapped[list[PaymentORM]] = relationship("PaymentORM", back_populates="tenant", lazy="select")

    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def full_name_ar(self) -> str:
        return f"{self.first_name_ar} {self.last_name_ar}".strip()

    def __repr__(self) -> str:
        return f"<TenantORM id={self.id} owner={self.owner_id} name='{self.first_name} {self.last_name}'>"
