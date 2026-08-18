"""
infrastructure/database/models/property_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
SQLAlchemy ORM model for properties.
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from infrastructure.database.models.contract_model import ContractORM
    from infrastructure.database.models.maintenance_model import MaintenanceORM
    from infrastructure.database.models.payment_model import PaymentORM
    from infrastructure.database.models.user_model import UserORM

from infrastructure.database.base import Base


class PropertyORM(Base):
    __tablename__ = "properties"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    reference_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(300), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(300), default="")
    property_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="available", index=True)
    furnishing_status: Mapped[str] = mapped_column(String(30), default="unfurnished")

    # Address (flattened)
    street: Mapped[str] = mapped_column(String(300), nullable=False)
    zone: Mapped[str] = mapped_column(String(200), default="")
    building: Mapped[str] = mapped_column(String(200), default="")
    floor: Mapped[str] = mapped_column(String(50), default="")
    unit: Mapped[str] = mapped_column(String(50), default="")
    city: Mapped[str] = mapped_column(String(100), default="Doha")
    state: Mapped[str] = mapped_column(String(100), default="")
    postal_code: Mapped[str] = mapped_column(String(20), default="")
    country: Mapped[str] = mapped_column(String(100), default="Qatar")
    street_ar: Mapped[str] = mapped_column(String(300), default="")
    zone_ar: Mapped[str] = mapped_column(String(200), default="")
    city_ar: Mapped[str] = mapped_column(String(100), default="الدوحة")
    country_ar: Mapped[str] = mapped_column(String(100), default="قطر")

    # Financials
    monthly_rent_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    monthly_rent_currency: Mapped[str] = mapped_column(String(5), default="QAR")
    security_deposit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    security_deposit_currency: Mapped[str] = mapped_column(String(5), default="QAR")

    # Physical
    bedrooms: Mapped[int] = mapped_column(Integer, default=0)
    bathrooms: Mapped[int] = mapped_column(Integer, default=0)
    area_sqm: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=Decimal("0"))
    floor_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_floors: Mapped[int | None] = mapped_column(Integer, nullable=True)
    year_built: Mapped[int | None] = mapped_column(Integer, nullable=True)
    parking_spaces: Mapped[int] = mapped_column(Integer, default=0)

    # Features
    has_pool: Mapped[bool] = mapped_column(Boolean, default=False)
    has_gym: Mapped[bool] = mapped_column(Boolean, default=False)
    has_elevator: Mapped[bool] = mapped_column(Boolean, default=False)
    has_balcony: Mapped[bool] = mapped_column(Boolean, default=False)
    has_garden: Mapped[bool] = mapped_column(Boolean, default=False)
    pets_allowed: Mapped[bool] = mapped_column(Boolean, default=False)

    description: Mapped[str] = mapped_column(Text, default="")
    description_ar: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    # Relationships
    owner: Mapped[UserORM] = relationship("UserORM", back_populates="properties")
    contracts: Mapped[list[ContractORM]] = relationship(
        "ContractORM", back_populates="property_", lazy="select"
    )
    maintenance_requests: Mapped[list[MaintenanceORM]] = relationship(
        "MaintenanceORM", back_populates="property_", lazy="select"
    )
    payments: Mapped[list[PaymentORM]] = relationship(
        "PaymentORM", back_populates="property_", lazy="select"
    )

    def __repr__(self) -> str:
        return f"<PropertyORM id={self.id} ref={self.reference_code!r} status={self.status!r}>"
