"""
infrastructure/database/models/maintenance_model.py
Multi-tenant: owner_id scopes maintenance requests to the property owner.
"""
from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from infrastructure.database.models.property_model import PropertyORM

from infrastructure.database.base import Base


class MaintenanceORM(Base):
    __tablename__ = "maintenance_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    #  Multi-tenancy 
    owner_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )

    reference_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    property_id: Mapped[int] = mapped_column(Integer, ForeignKey("properties.id"), nullable=False, index=True)
    tenant_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("tenants.id"), nullable=True)
    contract_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("contracts.id"), nullable=True)

    category: Mapped[str] = mapped_column(String(50), nullable=False)
    priority: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="open", index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    title_ar: Mapped[str] = mapped_column(String(300), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    description_ar: Mapped[str] = mapped_column(Text, default="")
    location_in_unit: Mapped[str] = mapped_column(String(200), default="")
    preferred_schedule: Mapped[str] = mapped_column(String(200), default="")

    assigned_to_user_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assigned_to_name: Mapped[str] = mapped_column(String(200), default="")
    assigned_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    estimated_cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    actual_cost_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2), nullable=True)
    cost_currency: Mapped[str] = mapped_column(String(5), default="QAR")
    is_billable_to_tenant: Mapped[bool] = mapped_column(Boolean, default=False)

    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    updates_json: Mapped[str] = mapped_column(Text, default="[]")
    media_paths_json: Mapped[str] = mapped_column(Text, default="[]")

    tenant_rating: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tenant_feedback: Mapped[str] = mapped_column(Text, default="")
    feedback_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    property_: Mapped[PropertyORM] = relationship("PropertyORM", back_populates="maintenance_requests")
