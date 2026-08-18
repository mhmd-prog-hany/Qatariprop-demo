"""
infrastructure/importexport/export_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Bulk Export Engine.
Generates styled, branded Excel exports with summary sheets.
"""
from __future__ import annotations

import io
from datetime import date, datetime
from decimal import Decimal
from typing import Any

import openpyxl
from openpyxl.styles import (
    Alignment, Border, Font, PatternFill, Side
)
from openpyxl.utils import get_column_letter
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from infrastructure.database.models.contract_model import ContractORM
from infrastructure.database.models.expense_model import ExpenseORM, ExpenseCategoryORM
from infrastructure.database.models.payment_model import PaymentORM
from infrastructure.database.models.property_model import PropertyORM
from infrastructure.database.models.tenant_model import TenantORM
from infrastructure.multitenancy.context import require_tenant_context


#  Style Helpers 

BRAND_RED = "8B1A1A"
BRAND_NAVY = "1A3C5E"
BRAND_GOLD = "C9A227"
LIGHT_GRAY = "F8F9FB"
BORDER_GRAY = "E5E9F0"


def _brand_fill(hex_color: str) -> PatternFill:
    return PatternFill(start_color=hex_color, end_color=hex_color, fill_type="solid")


def _border() -> Border:
    thin = Side(style="thin", color=BORDER_GRAY)
    return Border(left=thin, right=thin, top=thin, bottom=thin)


def _header_cell(ws, row: int, col: int, value: str, width: int | None = None) -> Any:
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = Font(bold=True, color="FFFFFF", size=11, name="Calibri")
    cell.fill = _brand_fill(BRAND_RED)
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    cell.border = _border()
    if width:
        ws.column_dimensions[get_column_letter(col)].width = width
    return cell


def _data_cell(ws, row: int, col: int, value: Any, bold: bool = False) -> Any:
    cell = ws.cell(row=row, column=col, value=value)
    cell.font = Font(size=10, bold=bold, name="Calibri")
    cell.border = _border()
    cell.fill = PatternFill(start_color=LIGHT_GRAY if row % 2 == 0 else "FFFFFF",
                            end_color=LIGHT_GRAY if row % 2 == 0 else "FFFFFF",
                            fill_type="solid")
    return cell


def _add_title_block(ws, title: str, subtitle: str = "") -> None:
    """Add a premium branded title block to the top of a sheet."""
    ws.insert_rows(1, 3)
    title_cell = ws["A1"]
    title_cell.value = f"QatariProp — {title}"
    title_cell.font = Font(bold=True, size=16, color=BRAND_RED, name="Calibri")
    if subtitle:
        ws["A2"].value = subtitle
        ws["A2"].font = Font(size=10, color="64748B", name="Calibri")
    ws["A3"].value = f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}"
    ws["A3"].font = Font(size=9, color="94A3B8", italic=True)
    ws.row_dimensions[1].height = 30


class BulkExportService:
    def __init__(self, session: Session) -> None:
        self._session = session

    #  Properties Export 

    def export_properties(self) -> bytes:
        ctx = require_tenant_context()
        props = self._session.execute(
            select(PropertyORM).where(PropertyORM.owner_id == ctx.owner_id)
            .order_by(PropertyORM.reference_code)
        ).scalars().all()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Properties"
        ws.sheet_view.rightToLeft = False

        headers = [
            ("Reference", 15), ("Name", 30), ("Arabic Name", 25),
            ("Type", 15), ("Status", 12), ("Street", 25), ("Zone", 20),
            ("Building", 20), ("Floor", 8), ("Unit", 8),
            ("Monthly Rent", 16), ("Currency", 10), ("Deposit", 16),
            ("Bedrooms", 10), ("Bathrooms", 10), ("Area m²", 12),
            ("Created", 18),
        ]

        ws.row_dimensions[1].height = 32
        for col_idx, (h, w) in enumerate(headers, 1):
            _header_cell(ws, 1, col_idx, h, w)

        for row_idx, p in enumerate(props, 2):
            data = [
                p.reference_code, p.name, p.name_ar,
                p.property_type, p.status,
                p.street, p.zone, p.building, p.floor, p.unit,
                float(p.monthly_rent_amount), p.monthly_rent_currency,
                float(p.security_deposit_amount),
                p.bedrooms, p.bathrooms, float(p.area_sqm),
                p.created_at.strftime("%Y-%m-%d") if p.created_at else "",
            ]
            for col_idx, val in enumerate(data, 1):
                cell = _data_cell(ws, row_idx, col_idx, val)
                if col_idx in (11, 13):  # amounts
                    cell.number_format = '#,##0.00'

        _add_title_block(ws, "Properties Report", f"Total: {len(props)} properties")

        # Summary sheet
        self._add_summary_sheet(wb, "Properties", [
            ("Total Properties", len(props)),
            ("Available", sum(1 for p in props if p.status == "available")),
            ("Occupied", sum(1 for p in props if p.status == "occupied")),
            ("In Maintenance", sum(1 for p in props if p.status == "maintenance")),
            ("Total Monthly Revenue", sum(float(p.monthly_rent_amount) for p in props if p.status == "occupied")),
        ])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def export_tenants(self) -> bytes:
        ctx = require_tenant_context()
        tenants = self._session.execute(
            select(TenantORM).where(TenantORM.owner_id == ctx.owner_id)
            .order_by(TenantORM.full_name)
        ).scalars().all()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Tenants"

        headers = [
            ("Full Name", 25), ("National ID", 18), ("Nationality", 12),
            ("Phone", 16), ("Email", 28), ("Gender", 10),
            ("Type", 15), ("Company", 25), ("Active", 8), ("Created", 18),
        ]
        ws.row_dimensions[1].height = 32
        for col_idx, (h, w) in enumerate(headers, 1):
            _header_cell(ws, 1, col_idx, h, w)

        for row_idx, t in enumerate(tenants, 2):
            data = [
                t.full_name, t.national_id, t.nationality,
                t.phone, t.email, getattr(t, "gender", ""),
                getattr(t, "tenant_type", "individual"), getattr(t, "company_name", ""),
                "Yes" if getattr(t, "is_active", True) else "No",
                t.created_at.strftime("%Y-%m-%d") if t.created_at else "",
            ]
            for col_idx, val in enumerate(data, 1):
                _data_cell(ws, row_idx, col_idx, val)

        _add_title_block(ws, "Tenants Report", f"Total: {len(tenants)} tenants")
        self._add_summary_sheet(wb, "Tenants", [
            ("Total Tenants", len(tenants)),
            ("Individual", sum(1 for t in tenants if getattr(t, "tenant_type", "individual") == "individual")),
            ("Company", sum(1 for t in tenants if getattr(t, "tenant_type", "individual") == "company")),
        ])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def export_payments(
        self,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> bytes:
        ctx = require_tenant_context()
        stmt = select(PaymentORM).where(PaymentORM.owner_id == ctx.owner_id)
        if date_from:
            stmt = stmt.where(PaymentORM.due_date >= date_from)
        if date_to:
            stmt = stmt.where(PaymentORM.due_date <= date_to)
        stmt = stmt.order_by(PaymentORM.due_date.desc())
        payments = self._session.execute(stmt).scalars().all()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Payments"

        headers = [
            ("Reference", 18), ("Contract", 16), ("Type", 18),
            ("Status", 12), ("Amount Due", 16), ("Amount Paid", 16),
            ("Late Fee", 12), ("Currency", 10), ("Due Date", 14),
            ("Payment Date", 14), ("Method", 15),
        ]
        ws.row_dimensions[1].height = 32
        for col_idx, (h, w) in enumerate(headers, 1):
            _header_cell(ws, 1, col_idx, h, w)

        total_due = total_paid = Decimal(0)
        for row_idx, p in enumerate(payments, 2):
            total_due += p.amount_due_amount or Decimal(0)
            total_paid += p.amount_paid_amount or Decimal(0)
            data = [
                p.reference_number,
                p.contract.contract_number if p.contract else "",
                p.payment_type, p.status,
                float(p.amount_due_amount),
                float(p.amount_paid_amount),
                float(p.late_fee_amount),
                p.amount_due_currency,
                p.due_date.isoformat() if p.due_date else "",
                p.payment_date.isoformat() if p.payment_date else "",
                p.payment_method or "",
            ]
            for col_idx, val in enumerate(data, 1):
                cell = _data_cell(ws, row_idx, col_idx, val)
                if col_idx in (5, 6, 7):
                    cell.number_format = '#,##0.00'

        _add_title_block(ws, "Payments Report", f"Total: {len(payments)} payments")
        self._add_summary_sheet(wb, "Payments", [
            ("Total Payments", len(payments)),
            ("Total Due", float(total_due)),
            ("Total Paid", float(total_paid)),
            ("Outstanding", float(total_due - total_paid)),
            ("Paid Count", sum(1 for p in payments if p.status == "paid")),
            ("Pending Count", sum(1 for p in payments if p.status == "pending")),
        ])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    def export_expenses(
        self,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> bytes:
        ctx = require_tenant_context()
        from sqlalchemy.orm import joinedload
        stmt = (
            select(ExpenseORM)
            .options(joinedload(ExpenseORM.category_), joinedload(ExpenseORM.vendor_))
            .where(ExpenseORM.owner_id == ctx.owner_id, ExpenseORM.is_deleted == False)
        )
        if date_from:
            stmt = stmt.where(ExpenseORM.expense_date >= date_from)
        if date_to:
            stmt = stmt.where(ExpenseORM.expense_date <= date_to)
        stmt = stmt.order_by(ExpenseORM.expense_date.desc())
        expenses = self._session.execute(stmt).unique().scalars().all()

        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Expenses"

        headers = [
            ("Reference", 18), ("Title", 30), ("Category", 20),
            ("Vendor", 25), ("Amount", 14), ("Tax", 12), ("Total", 14),
            ("Currency", 10), ("Date", 14), ("Status", 12),
            ("Invoice #", 18), ("Notes", 30),
        ]
        ws.row_dimensions[1].height = 32
        for col_idx, (h, w) in enumerate(headers, 1):
            _header_cell(ws, 1, col_idx, h, w)

        total_amount = Decimal(0)
        for row_idx, e in enumerate(expenses, 2):
            total_amount += e.total_amount or Decimal(0)
            data = [
                e.reference_number, e.title,
                e.category_.name if e.category_ else "",
                e.vendor_.name if e.vendor_ else "",
                float(e.amount), float(e.tax_amount), float(e.total_amount),
                e.currency,
                e.expense_date.isoformat() if e.expense_date else "",
                e.status, e.invoice_number, e.notes,
            ]
            for col_idx, val in enumerate(data, 1):
                cell = _data_cell(ws, row_idx, col_idx, val)
                if col_idx in (5, 6, 7):
                    cell.number_format = '#,##0.00'

        _add_title_block(ws, "Expenses Report", f"Total: {len(expenses)} expenses")
        self._add_summary_sheet(wb, "Expenses", [
            ("Total Expenses", len(expenses)),
            ("Total Amount", float(total_amount)),
            ("Paid", sum(1 for e in expenses if e.status == "paid")),
            ("Pending", sum(1 for e in expenses if e.status == "pending")),
        ])

        buf = io.BytesIO()
        wb.save(buf)
        return buf.getvalue()

    #  Summary Sheet 

    def _add_summary_sheet(self, wb: openpyxl.Workbook, title: str, rows: list[tuple]) -> None:
        ws = wb.create_sheet("Summary")
        ws["A1"] = f"Summary — {title}"
        ws["A1"].font = Font(bold=True, size=14, color=BRAND_RED)
        ws.row_dimensions[1].height = 28
        ws.column_dimensions["A"].width = 30
        ws.column_dimensions["B"].width = 20

        for row_idx, (label, value) in enumerate(rows, 3):
            label_cell = ws.cell(row=row_idx, column=1, value=label)
            label_cell.font = Font(bold=True, size=11)
            label_cell.fill = _brand_fill(LIGHT_GRAY)
            label_cell.border = _border()

            value_cell = ws.cell(row=row_idx, column=2, value=value)
            value_cell.font = Font(bold=isinstance(value, (int, float)) and True, size=11)
            value_cell.border = _border()
            if isinstance(value, float):
                value_cell.number_format = "#,##0.00"
