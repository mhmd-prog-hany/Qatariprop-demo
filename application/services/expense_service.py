"""
application/services/expense_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Expense Management Service.
Handles expense CRUD, approval workflow, vendor management, analytics.
"""
from __future__ import annotations

import logging
from datetime import UTC, date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from infrastructure.database.models.expense_model import (
    ExpenseCategoryORM, ExpenseORM, VendorORM
)
from infrastructure.multitenancy.context import require_tenant_context
from infrastructure.multitenancy.guards import apply_owner_filter

logger = logging.getLogger(__name__)


class ExpenseService:
    """
    Enterprise-grade expense management.
    All operations are multi-tenant scoped via TenantContext.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    #  Reference Generation 

    def _next_ref(self) -> str:
        count = self._session.execute(
            select(func.count()).select_from(ExpenseORM)
        ).scalar() or 0
        return f"EXP-{datetime.now(UTC).year}-{count + 1:05d}"

    #  Categories 

    def list_categories(self) -> list[dict]:
        ctx = require_tenant_context()
        stmt = (
            select(ExpenseCategoryORM)
            .where(
                ExpenseCategoryORM.owner_id == ctx.owner_id,
                ExpenseCategoryORM.is_active == True,
                ExpenseCategoryORM.parent_id == None,
            )
            .order_by(ExpenseCategoryORM.sort_order, ExpenseCategoryORM.name)
        )
        cats = self._session.execute(stmt).scalars().all()
        return [self._cat_to_dict(c) for c in cats]

    def get_or_create_default_categories(self) -> list[dict]:
        ctx = require_tenant_context()
        existing = self._session.execute(
            select(func.count()).select_from(ExpenseCategoryORM)
            .where(ExpenseCategoryORM.owner_id == ctx.owner_id)
        ).scalar() or 0

        if existing == 0:
            defaults = [
                ("صيانة", "Maintenance", "#8B1A1A", "wrench", 1),
                ("خدمات", "Utilities", "#1A3C5E", "zap", 2),
                ("إدارة", "Management", "#C9A227", "briefcase", 3),
                ("تأمين", "Insurance", "#059669", "shield", 4),
                ("إصلاحات", "Repairs", "#d97706", "tool", 5),
                ("تنظيف", "Cleaning", "#7c3aed", "sparkles", 6),
                ("أمن", "Security", "#dc2626", "lock", 7),
                ("متفرقات", "Miscellaneous", "#64748b", "more-horizontal", 8),
            ]
            for name_ar, name_en, color, icon, order in defaults:
                cat = ExpenseCategoryORM(
                    owner_id=ctx.owner_id,
                    name=name_en,
                    name_ar=name_ar,
                    color=color,
                    icon=icon,
                    sort_order=order,
                )
                self._session.add(cat)
            self._session.flush()

        return self.list_categories()

    def create_category(self, data: dict) -> dict:
        ctx = require_tenant_context()
        cat = ExpenseCategoryORM(
            owner_id=ctx.owner_id,
            name=data["name"],
            name_ar=data.get("name_ar", ""),
            color=data.get("color", "#8B1A1A"),
            icon=data.get("icon", "receipt"),
            parent_id=data.get("parent_id"),
            sort_order=data.get("sort_order", 0),
        )
        self._session.add(cat)
        self._session.flush()
        return self._cat_to_dict(cat)

    def _cat_to_dict(self, c: ExpenseCategoryORM) -> dict:
        return {
            "id": c.id,
            "name": c.name,
            "name_ar": c.name_ar,
            "color": c.color,
            "icon": c.icon,
            "parent_id": c.parent_id,
            "sort_order": c.sort_order,
        }

    #  Vendors 

    def list_vendors(self, active_only: bool = True) -> list[dict]:
        ctx = require_tenant_context()
        stmt = select(VendorORM).where(VendorORM.owner_id == ctx.owner_id)
        if active_only:
            stmt = stmt.where(VendorORM.is_active == True)
        stmt = stmt.order_by(VendorORM.name)
        vendors = self._session.execute(stmt).scalars().all()
        return [self._vendor_to_dict(v) for v in vendors]

    def get_vendor(self, vendor_id: int) -> dict | None:
        ctx = require_tenant_context()
        v = self._session.execute(
            select(VendorORM).where(
                VendorORM.id == vendor_id,
                VendorORM.owner_id == ctx.owner_id,
            )
        ).scalar_one_or_none()
        return self._vendor_to_dict(v) if v else None

    def create_vendor(self, data: dict) -> dict:
        ctx = require_tenant_context()
        vendor = VendorORM(
            owner_id=ctx.owner_id,
            name=data["name"],
            name_ar=data.get("name_ar", ""),
            vendor_type=data.get("vendor_type", "contractor"),
            contact_name=data.get("contact_name", ""),
            phone=data.get("phone", ""),
            email=data.get("email", ""),
            address=data.get("address", ""),
            tax_id=data.get("tax_id", ""),
            bank_details=data.get("bank_details", ""),
            notes=data.get("notes", ""),
            rating=data.get("rating", 0),
        )
        self._session.add(vendor)
        self._session.flush()
        return self._vendor_to_dict(vendor)

    def update_vendor(self, vendor_id: int, data: dict) -> dict | None:
        ctx = require_tenant_context()
        vendor = self._session.execute(
            select(VendorORM).where(
                VendorORM.id == vendor_id,
                VendorORM.owner_id == ctx.owner_id,
            )
        ).scalar_one_or_none()
        if not vendor:
            return None
        for field in ["name", "name_ar", "vendor_type", "contact_name", "phone",
                      "email", "address", "tax_id", "bank_details", "notes",
                      "rating", "is_active"]:
            if field in data:
                setattr(vendor, field, data[field])
        vendor.updated_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return self._vendor_to_dict(vendor)

    def _vendor_to_dict(self, v: VendorORM) -> dict:
        return {
            "id": v.id,
            "name": v.name,
            "name_ar": v.name_ar,
            "vendor_type": v.vendor_type,
            "contact_name": v.contact_name,
            "phone": v.phone,
            "email": v.email,
            "address": v.address,
            "tax_id": v.tax_id,
            "rating": v.rating,
            "is_active": v.is_active,
            "notes": v.notes,
        }

    #  Expenses 

    def list_expenses(
        self,
        property_id: int | None = None,
        category_id: int | None = None,
        vendor_id: int | None = None,
        status: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 25,
    ) -> tuple[list[dict], int]:
        ctx = require_tenant_context()
        stmt = (
            select(ExpenseORM)
            .options(
                joinedload(ExpenseORM.category_),
                joinedload(ExpenseORM.vendor_),
                joinedload(ExpenseORM.property_),
            )
            .where(
                ExpenseORM.owner_id == ctx.owner_id,
                ExpenseORM.is_deleted == False,
            )
        )
        if property_id:
            stmt = stmt.where(ExpenseORM.property_id == property_id)
        if category_id:
            stmt = stmt.where(ExpenseORM.category_id == category_id)
        if vendor_id:
            stmt = stmt.where(ExpenseORM.vendor_id == vendor_id)
        if status:
            stmt = stmt.where(ExpenseORM.status == status)
        if date_from:
            stmt = stmt.where(ExpenseORM.expense_date >= date_from)
        if date_to:
            stmt = stmt.where(ExpenseORM.expense_date <= date_to)
        if search:
            from sqlalchemy import or_
            stmt = stmt.where(
                or_(
                    ExpenseORM.title.ilike(f"%{search}%"),
                    ExpenseORM.reference_number.ilike(f"%{search}%"),
                    ExpenseORM.invoice_number.ilike(f"%{search}%"),
                )
            )

        count_stmt = select(func.count()).select_from(
            stmt.with_only_columns(ExpenseORM.id).subquery()
        )
        total = self._session.execute(count_stmt).scalar() or 0

        stmt = stmt.order_by(ExpenseORM.expense_date.desc(), ExpenseORM.id.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = self._session.execute(stmt).unique().scalars().all()
        return [self._expense_to_dict(r) for r in rows], total

    def get_expense(self, expense_id: int) -> dict | None:
        ctx = require_tenant_context()
        exp = self._session.execute(
            select(ExpenseORM)
            .options(
                joinedload(ExpenseORM.category_),
                joinedload(ExpenseORM.vendor_),
                joinedload(ExpenseORM.property_),
            )
            .where(
                ExpenseORM.id == expense_id,
                ExpenseORM.owner_id == ctx.owner_id,
                ExpenseORM.is_deleted == False,
            )
        ).unique().scalar_one_or_none()
        return self._expense_to_dict(exp) if exp else None

    def create_expense(self, data: dict) -> dict:
        ctx = require_tenant_context()
        amount = Decimal(str(data["amount"]))
        tax = Decimal(str(data.get("tax_amount", "0")))
        total = amount + tax

        exp = ExpenseORM(
            owner_id=ctx.owner_id,
            reference_number=self._next_ref(),
            title=data["title"],
            description=data.get("description", ""),
            property_id=data.get("property_id") or None,
            building_name=data.get("building_name", ""),
            category_id=data.get("category_id") or None,
            vendor_id=data.get("vendor_id") or None,
            amount=amount,
            currency=data.get("currency", "QAR"),
            tax_amount=tax,
            total_amount=total,
            expense_date=data["expense_date"] if isinstance(data["expense_date"], date)
                         else date.fromisoformat(str(data["expense_date"])),
            due_date=data.get("due_date") or None,
            status=data.get("status", "pending"),
            approval_status=data.get("approval_status", "auto_approved"),
            payment_method=data.get("payment_method", ""),
            payment_reference=data.get("payment_reference", ""),
            invoice_number=data.get("invoice_number", ""),
            is_recurring=bool(data.get("is_recurring", False)),
            recurrence_pattern=data.get("recurrence_pattern", ""),
            notes=data.get("notes", ""),
            tags=data.get("tags", ""),
        )
        self._session.add(exp)
        self._session.flush()
        logger.info("Expense created: %s", exp.reference_number)
        return self._expense_to_dict(exp)

    def update_expense(self, expense_id: int, data: dict) -> dict | None:
        ctx = require_tenant_context()
        exp = self._session.execute(
            select(ExpenseORM).where(
                ExpenseORM.id == expense_id,
                ExpenseORM.owner_id == ctx.owner_id,
                ExpenseORM.is_deleted == False,
            )
        ).scalar_one_or_none()
        if not exp:
            return None

        for field in ["title", "description", "building_name", "payment_method",
                      "payment_reference", "invoice_number", "notes", "tags",
                      "status", "currency"]:
            if field in data:
                setattr(exp, field, data[field])

        if "property_id" in data:
            exp.property_id = data["property_id"] or None
        if "category_id" in data:
            exp.category_id = data["category_id"] or None
        if "vendor_id" in data:
            exp.vendor_id = data["vendor_id"] or None
        if "amount" in data:
            exp.amount = Decimal(str(data["amount"]))
        if "tax_amount" in data:
            exp.tax_amount = Decimal(str(data["tax_amount"]))
        exp.total_amount = exp.amount + exp.tax_amount
        if "expense_date" in data:
            exp.expense_date = (
                data["expense_date"] if isinstance(data["expense_date"], date)
                else date.fromisoformat(str(data["expense_date"]))
            )
        if "paid_date" in data and data["paid_date"]:
            exp.paid_date = (
                data["paid_date"] if isinstance(data["paid_date"], date)
                else date.fromisoformat(str(data["paid_date"]))
            )
            if data.get("status") == "paid" or exp.status != "paid":
                exp.status = "paid"

        exp.updated_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return self._expense_to_dict(exp)

    def soft_delete(self, expense_id: int) -> bool:
        ctx = require_tenant_context()
        exp = self._session.execute(
            select(ExpenseORM).where(
                ExpenseORM.id == expense_id,
                ExpenseORM.owner_id == ctx.owner_id,
            )
        ).scalar_one_or_none()
        if not exp:
            return False
        exp.is_deleted = True
        exp.deleted_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()
        return True

    def approve_expense(self, expense_id: int, approver_id: int) -> dict | None:
        ctx = require_tenant_context()
        exp = self._session.execute(
            select(ExpenseORM).where(
                ExpenseORM.id == expense_id,
                ExpenseORM.owner_id == ctx.owner_id,
            )
        ).scalar_one_or_none()
        if not exp:
            return None
        exp.approval_status = "approved"
        exp.approved_by_id = approver_id
        exp.approved_at = datetime.now(UTC).replace(tzinfo=None)
        exp.status = "approved"
        self._session.flush()
        return self._expense_to_dict(exp)

    #  Analytics 

    def summary(self, date_from: date, date_to: date) -> dict[str, Any]:
        ctx = require_tenant_context()
        stmt = select(
            func.count(ExpenseORM.id),
            func.coalesce(func.sum(ExpenseORM.total_amount), 0),
        ).where(
            ExpenseORM.owner_id == ctx.owner_id,
            ExpenseORM.is_deleted == False,
            ExpenseORM.expense_date >= date_from,
            ExpenseORM.expense_date <= date_to,
        )
        count, total = self._session.execute(stmt).one()

        paid_stmt = stmt.where(ExpenseORM.status == "paid")
        paid_count, paid_total = self._session.execute(paid_stmt).one()

        by_cat = self._session.execute(
            select(
                ExpenseCategoryORM.name,
                ExpenseCategoryORM.color,
                func.coalesce(func.sum(ExpenseORM.total_amount), 0).label("total"),
            )
            .join(ExpenseORM, ExpenseORM.category_id == ExpenseCategoryORM.id, isouter=True)
            .where(
                ExpenseORM.owner_id == ctx.owner_id,
                ExpenseORM.is_deleted == False,
                ExpenseORM.expense_date >= date_from,
                ExpenseORM.expense_date <= date_to,
            )
            .group_by(ExpenseCategoryORM.name, ExpenseCategoryORM.color)
            .order_by(func.sum(ExpenseORM.total_amount).desc())
        ).all()

        return {
            "total_count": count,
            "total_amount": float(total),
            "paid_count": paid_count,
            "paid_amount": float(paid_total),
            "pending_amount": float(total) - float(paid_total),
            "by_category": [
                {"name": r.name, "color": r.color, "total": float(r.total)}
                for r in by_cat
            ],
        }

    def monthly_trend(self, year: int) -> list[dict]:
        ctx = require_tenant_context()
        from sqlalchemy import extract
        rows = self._session.execute(
            select(
                extract("month", ExpenseORM.expense_date).label("month"),
                func.coalesce(func.sum(ExpenseORM.total_amount), 0).label("total"),
            )
            .where(
                ExpenseORM.owner_id == ctx.owner_id,
                ExpenseORM.is_deleted == False,
                extract("year", ExpenseORM.expense_date) == year,
            )
            .group_by(extract("month", ExpenseORM.expense_date))
            .order_by(extract("month", ExpenseORM.expense_date))
        ).all()
        result = {int(r.month): float(r.total) for r in rows}
        return [{"month": m, "total": result.get(m, 0.0)} for m in range(1, 13)]

    def _expense_to_dict(self, exp: ExpenseORM) -> dict:
        return {
            "id": exp.id,
            "reference_number": exp.reference_number,
            "title": exp.title,
            "description": exp.description,
            "property_id": exp.property_id,
            "property_name": exp.property_.name if exp.property_ else "",
            "building_name": exp.building_name,
            "category_id": exp.category_id,
            "category_name": exp.category_.name if exp.category_ else "",
            "category_color": exp.category_.color if exp.category_ else "#64748b",
            "vendor_id": exp.vendor_id,
            "vendor_name": exp.vendor_.name if exp.vendor_ else "",
            "amount": float(exp.amount),
            "currency": exp.currency,
            "tax_amount": float(exp.tax_amount),
            "total_amount": float(exp.total_amount),
            "expense_date": exp.expense_date.isoformat() if exp.expense_date else "",
            "due_date": exp.due_date.isoformat() if exp.due_date else "",
            "paid_date": exp.paid_date.isoformat() if exp.paid_date else "",
            "status": exp.status,
            "approval_status": exp.approval_status,
            "payment_method": exp.payment_method,
            "payment_reference": exp.payment_reference,
            "invoice_number": exp.invoice_number,
            "is_recurring": exp.is_recurring,
            "recurrence_pattern": exp.recurrence_pattern,
            "notes": exp.notes,
            "tags": exp.tags,
            "created_at": exp.created_at.isoformat() if exp.created_at else "",
        }
