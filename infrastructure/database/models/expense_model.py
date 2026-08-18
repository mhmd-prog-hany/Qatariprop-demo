"""
infrastructure/database/models/expense_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Expense Management System — ORM Models.
Tracks building/unit/operational expenses with vendors, approvals, recurrence.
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
    from infrastructure.database.models.property_model import PropertyORM
    from infrastructure.database.models.user_model import UserORM

from infrastructure.database.base import Base


class ExpenseCategoryORM(Base):
    __tablename__ = "expense_categories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(150), default="")
    parent_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("expense_categories.id"), nullable=True)
    color: Mapped[str] = mapped_column(String(20), default="#8B1A1A")
    icon: Mapped[str] = mapped_column(String(50), default="receipt")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))

    expenses: Mapped[list[ExpenseORM]] = relationship("ExpenseORM", back_populates="category_", lazy="select")
    children: Mapped[list[ExpenseCategoryORM]] = relationship("ExpenseCategoryORM", lazy="select")

    def __repr__(self) -> str:
        return f"<ExpenseCategoryORM id={self.id} name={self.name!r}>"


class VendorORM(Base):
    __tablename__ = "vendors"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    name_ar: Mapped[str] = mapped_column(String(200), default="")
    vendor_type: Mapped[str] = mapped_column(String(50), default="contractor")  # contractor|supplier|utility|service
    contact_name: Mapped[str] = mapped_column(String(200), default="")
    phone: Mapped[str] = mapped_column(String(50), default="")
    email: Mapped[str] = mapped_column(String(200), default="")
    address: Mapped[str] = mapped_column(Text, default="")
    tax_id: Mapped[str] = mapped_column(String(100), default="")
    bank_details: Mapped[str] = mapped_column(Text, default="")
    notes: Mapped[str] = mapped_column(Text, default="")
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    rating: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    expenses: Mapped[list[ExpenseORM]] = relationship("ExpenseORM", back_populates="vendor_", lazy="select")

    def __repr__(self) -> str:
        return f"<VendorORM id={self.id} name={self.name!r}>"


class ExpenseORM(Base):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, index=True)

    reference_number: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")

    # Scope: property or building-level
    property_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("properties.id"), nullable=True, index=True)
    building_name: Mapped[str] = mapped_column(String(200), default="")  # building-level grouping

    category_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("expense_categories.id"), nullable=True, index=True)
    vendor_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("vendors.id"), nullable=True, index=True)

    # Amounts
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(5), default="QAR")
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0"))
    total_amount: Mapped[Decimal] = mapped_column(Numeric(14, 2), nullable=False)

    # Dates
    expense_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    paid_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Status & workflow
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending", index=True)
    # pending | approved | paid | rejected | cancelled
    approval_status: Mapped[str] = mapped_column(String(30), default="auto_approved")
    # auto_approved | pending_approval | approved | rejected
    approved_by_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    rejection_reason: Mapped[str] = mapped_column(Text, default="")

    # Payment
    payment_method: Mapped[str] = mapped_column(String(50), default="")
    payment_reference: Mapped[str] = mapped_column(String(200), default="")
    invoice_number: Mapped[str] = mapped_column(String(100), default="")

    # Recurrence
    is_recurring: Mapped[bool] = mapped_column(Boolean, default=False)
    recurrence_pattern: Mapped[str] = mapped_column(String(30), default="")  # monthly|quarterly|yearly
    recurrence_end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    parent_expense_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("expenses.id"), nullable=True)

    # Attachments (JSON paths)
    attachments_json: Mapped[str] = mapped_column(Text, default="[]")

    notes: Mapped[str] = mapped_column(Text, default="")
    tags: Mapped[str] = mapped_column(String(500), default="")

    # Soft delete
    is_deleted: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    # Relationships
    property_: Mapped[PropertyORM | None] = relationship("PropertyORM", lazy="select", foreign_keys=[property_id])
    category_: Mapped[ExpenseCategoryORM | None] = relationship("ExpenseCategoryORM", back_populates="expenses", lazy="select")
    vendor_: Mapped[VendorORM | None] = relationship("VendorORM", back_populates="expenses", lazy="select")

    def __repr__(self) -> str:
        return f"<ExpenseORM id={self.id} ref={self.reference_number!r} amount={self.amount}>"
