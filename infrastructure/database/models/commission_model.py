"""
infrastructure/database/models/commission_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Commission Engine — ORM Models.
Supports configurable rules, brokerage splits, approval workflows.
"""
from __future__ import annotations

from datetime import UTC, date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from infrastructure.database.models.contract_model import ContractORM
    from infrastructure.database.models.user_model import UserORM

from infrastructure.database.base import Base


class CommissionRuleORM(Base):
    """Configurable commission rules per owner/agency."""
    __tablename__ = "commission_rules"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")

    rule_type: Mapped[str] = mapped_column(String(30), nullable=False, default="percentage")
    # percentage | fixed | tiered | first_month

    # For percentage rules
    percentage: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("5.000"))
    # For fixed rules
    fixed_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(5), default="QAR")

    # For tiered rules (JSON: [{min_rent, max_rent, pct}])
    tiers_json: Mapped[str] = mapped_column(Text, default="[]")

    # Scope
    applies_to: Mapped[str] = mapped_column(String(30), default="all")
    # all | residential | commercial | specific_property

    # Agent split
    agent_split_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("50.000"))
    agency_split_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("50.000"))
    owner_split_pct: Mapped[Decimal] = mapped_column(Numeric(6, 3), default=Decimal("0.000"))

    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    is_default: Mapped[bool] = mapped_column(Boolean, default=False)
    requires_approval: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    commissions: Mapped[list[CommissionORM]] = relationship("CommissionORM", back_populates="rule_", lazy="select")

    def __repr__(self) -> str:
        return f"<CommissionRuleORM id={self.id} name={self.name!r}>"


class AgentORM(Base):
    """Real estate agents / brokers tracked in the system."""
    __tablename__ = "agents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    name: Mapped[str] = mapped_column(String(200), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(200), default="")
    agent_code: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    agency_name: Mapped[str] = mapped_column(String(200), default="")
    license_number: Mapped[str] = mapped_column(String(100), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    bank_details: Mapped[str] = mapped_column(Text, default="")
    commission_rule_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("commission_rules.id"), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    commissions: Mapped[list[CommissionORM]] = relationship("CommissionORM", back_populates="agent_", lazy="select")

    def __repr__(self) -> str:
        return f"<AgentORM id={self.id} code={self.agent_code!r}>"


class CommissionORM(Base):
    """Individual commission record linked to a contract."""
    __tablename__ = "commissions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    reference_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    contract_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("contracts.id"), nullable=True, index=True)
    agent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("agents.id"), nullable=True, index=True)
    rule_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("commission_rules.id"), nullable=True)

    commission_type: Mapped[str] = mapped_column(String(30), nullable=False, default="contract")
    # contract | renewal | referral | management | sale

    # Calculation
    base_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    # Annual rent or transaction value
    rule_snapshot_json: Mapped[str] = mapped_column(Text, default="{}")
    # Snapshot of rule at time of calculation

    gross_commission: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    agent_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    agency_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    owner_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    currency: Mapped[str] = mapped_column(String(5), default="QAR")

    # Manual override
    is_manual_override: Mapped[bool] = mapped_column(Boolean, default=False)
    override_reason: Mapped[str] = mapped_column(Text, default="")
    override_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Dates
    commission_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Status
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    # pending | approved | paid | cancelled | disputed
    approval_status: Mapped[str] = mapped_column(String(30), default="auto_approved")
    approved_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Payout
    agent_paid_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    agency_paid_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    payment_reference: Mapped[str] = mapped_column(String(200), default="")

    notes: Mapped[str] = mapped_column(Text, default="")
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    contract: Mapped[ContractORM | None] = relationship("ContractORM", lazy="select")
    agent_: Mapped[AgentORM | None] = relationship("AgentORM", back_populates="commissions", lazy="select")
    rule_: Mapped[CommissionRuleORM | None] = relationship("CommissionRuleORM", back_populates="commissions", lazy="select")

    def __repr__(self) -> str:
        return f"<CommissionORM id={self.id} ref={self.reference_number!r} gross={self.gross_commission}>"
