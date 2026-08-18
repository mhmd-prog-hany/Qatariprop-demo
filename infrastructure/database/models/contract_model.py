"""
infrastructure/database/models/contract_model.py
"""
from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from infrastructure.database.models.payment_model import PaymentORM
    from infrastructure.database.models.property_model import PropertyORM
    from infrastructure.database.models.tenant_model import TenantORM

from infrastructure.database.base import Base


class ContractORM(Base):
    __tablename__ = "contracts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    contract_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    property_id: Mapped[int] = mapped_column(Integer, ForeignKey("properties.id"), nullable=False, index=True)
    tenant_id: Mapped[int] = mapped_column(Integer, ForeignKey("tenants.id"), nullable=False, index=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft", index=True)

    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    monthly_rent_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    monthly_rent_currency: Mapped[str] = mapped_column(String(5), default="QAR")
    security_deposit_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), default=Decimal("0"))
    security_deposit_currency: Mapped[str] = mapped_column(String(5), default="QAR")

    payment_frequency: Mapped[str] = mapped_column(String(30), default="monthly")
    next_payment_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    grace_period_days: Mapped[int] = mapped_column(Integer, default=5)
    late_fee_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), default=Decimal("5.0"))
    payment_day: Mapped[int] = mapped_column(Integer, default=1)
    special_conditions: Mapped[str] = mapped_column(Text, nullable=True, default="")
    auto_renew: Mapped[bool] = mapped_column(Boolean, default=False)
    renewal_notice_days: Mapped[int] = mapped_column(Integer, default=30)
    parent_contract_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("contracts.id"), nullable=True)

    signed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    signed_by_tenant: Mapped[bool] = mapped_column(Boolean, default=False)
    signed_by_owner: Mapped[bool] = mapped_column(Boolean, default=False)

    terminated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    termination_reason: Mapped[str | None] = mapped_column(String(50), nullable=True)
    termination_notes: Mapped[str] = mapped_column(Text, default="")
    termination_effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    renewed_to_contract_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    notes: Mapped[str] = mapped_column(Text, default="")
    document_path: Mapped[str] = mapped_column(String(500), default="")

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None), onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    # Relationships
    property_: Mapped[PropertyORM] = relationship("PropertyORM", back_populates="contracts")
    tenant: Mapped[TenantORM] = relationship("TenantORM", back_populates="contracts")
    payments: Mapped[list[PaymentORM]] = relationship("PaymentORM", back_populates="contract")

    def __repr__(self) -> str:
        return f"<ContractORM id={self.id} number={self.contract_number!r} status={self.status!r}>"
