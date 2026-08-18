"""
presentation/web/routers/pdf_router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise PDF Generation Routes — Multi-Tenant Edition.

All ownership checks are delegated to TenantContext guards (assert_owns /
apply_owner_filter through repositories) rather than ad-hoc
``entity.owner_id != current_user.id`` comparisons.  This keeps the
isolation logic centralised and consistent with the rest of the codebase.

Endpoints:
  GET /pdf/contract/{contract_id}        — rental contract PDF
  GET /pdf/invoice/{payment_id}          — invoice PDF
  GET /pdf/receipt/{payment_id}          — payment receipt PDF
  GET /pdf/tenant/{tenant_id}/statement  — tenant statement PDF
  GET /pdf/owner/statement               — owner financial statement
  GET /pdf/property/{property_id}/report — property report PDF
  GET /pdf/maintenance/report            — maintenance report PDF
"""
from __future__ import annotations

import hashlib
import logging
from datetime import date, timedelta
from decimal import Decimal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse, Response

from domain.exceptions import (
    AuthorizationError,
    ContractNotFoundError,
    PDFGenerationError,
    PropertyNotFoundError,
    TenantNotFoundError,
)
from infrastructure.container import Container
from infrastructure.multitenancy.guards import assert_owns
from presentation.web.deps import get_container, get_current_user
from services.pdf import get_pdf_service

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/pdf", tags=["pdf"])


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _verification_code(seed: str) -> str:
    """Generate a short human-readable verification code."""
    h = hashlib.sha256(seed.encode()).hexdigest()
    return f"QP-{h[:4].upper()}-{h[4:8].upper()}-{h[8:12].upper()}"


def _pdf_response(pdf_bytes: bytes, filename: str, disposition: str = "inline") -> Response:
    return Response(
        content    = pdf_bytes,
        media_type = "application/pdf",
        headers    = {
            "Content-Disposition": f'{disposition}; filename="{filename}"',
            "Content-Length":       str(len(pdf_bytes)),
            "Cache-Control":        "private, max-age=300",
        },
    )


def _qr_uri(data: str) -> str:
    try:
        from services.pdf import _qr_data_uri
        return _qr_data_uri(data)
    except Exception:
        return ""


# ---------------------------------------------------------------------------
# Rental Contract PDF
# ---------------------------------------------------------------------------

@router.get("/contract/{contract_id}")
async def contract_pdf(
    contract_id: int,
    request: Request,
    download: bool = False,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """
    Generate a bilingual rental contract PDF.

    Ownership check: contract_repository.get_by_id() calls
    apply_owner_filter() automatically — returns None if the contract
    does not belong to the current tenant.
    """
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        # Repository enforces tenant isolation via TenantContext
        contract = container.contract_repository.get_by_id(contract_id)
        if not contract:
            return Response(status_code=404)

        property_ = container.property_repository.get_by_id(contract.property_id)
        tenant    = container.tenant_repository.get_by_id(contract.tenant_id)
        owner     = container.user_repository.get_by_id(contract.owner_id)
        if not all([property_, tenant, owner]):
            return Response(status_code=404)

        # Build payment schedule
        months = max(1, (contract.end_date - contract.start_date).days // 30)
        schedule = []
        for i in range(months):
            due = date(
                contract.start_date.year + (contract.start_date.month + i - 1) // 12,
                (contract.start_date.month + i - 1) % 12 + 1,
                contract.start_date.day,
            )
            schedule.append({
                "due_date":    due,
                "description": f"إيجار شهر {i+1} / Month {i+1} Rent",
                "amount":      contract.monthly_rent_amount,
                "status":      "pending",
            })

        duration_months = months
        annual_rent     = contract.monthly_rent_amount * 12
        total_value     = contract.monthly_rent_amount * Decimal(str(months))
        ver_code        = _verification_code(f"contract:{contract.contract_number}")

        context = {
            "contract":            contract,
            "property":            property_,
            "tenant":              tenant,
            "owner":               owner,
            "duration_months":     duration_months,
            "annual_rent":         annual_rent,
            "payment_schedule":    schedule,
            "total_contract_value":total_value,
            "verification_code":   ver_code,
            "qr_uri":              _qr_uri(f"QatariProp:CONTRACT:{contract.contract_number}:{ver_code}"),
        }

        pdf_bytes   = get_pdf_service().generate_contract_pdf(context)
        filename    = f"contract_{contract.contract_number}.pdf"
        disposition = "attachment" if download else "inline"

        return _pdf_response(pdf_bytes, filename, disposition)

    except PDFGenerationError as exc:
        logger.error("Contract PDF failed: %s", exc)
        return Response(status_code=500, content=str(exc))
    except AuthorizationError as exc:
        logger.warning("PDF auth violation: %s", exc)
        return Response(status_code=403)


# ---------------------------------------------------------------------------
# Invoice PDF
# ---------------------------------------------------------------------------

@router.get("/invoice/{payment_id}")
async def invoice_pdf(
    payment_id: int,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """
    Generate an invoice PDF for a payment.

    Ownership is enforced by payment_repository.get_by_id() via
    apply_owner_filter().
    """
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        payment = container.payment_repository.get_by_id(payment_id)
        if not payment:
            return Response(status_code=404)

        contract  = container.contract_repository.get_by_id(payment.contract_id)
        property_ = container.property_repository.get_by_id(payment.property_id)
        tenant    = container.tenant_repository.get_by_id(payment.tenant_id)
        owner     = container.user_repository.get_by_id(current_user.id)

        invoice_num = f"INV-{payment.id:06d}"
        ver_code    = _verification_code(f"invoice:{payment.id}")

        context = {
            "invoice": type("Inv", (), {
                "invoice_number":  invoice_num,
                "created_at":      payment.created_at,
                "due_date":        payment.due_date or payment.created_at,
                "contract_number": contract.contract_number if contract else "—",
                "period_label":    getattr(payment, "description", "—"),
            })(),
            "owner":   owner,
            "tenant":  tenant,
            "property":property_,
            "line_items": [{
                "description": f"إيجار / Rent — {getattr(payment,'description','')}",
                "period":      str(getattr(payment, "due_date", "")),
                "amount":      payment.amount,
                "status":      "unpaid" if payment.status != "paid" else "paid",
            }],
            "currency":          getattr(payment, "currency", "QAR"),
            "subtotal":          payment.amount,
            "discount":          Decimal("0"),
            "vat":               Decimal("0"),
            "vat_rate":          0,
            "total":             payment.amount,
            "payments":          [],
            "total_paid":        Decimal("0"),
            "balance":           payment.amount,
            "notes":             "",
            "verification_code": ver_code,
            "qr_uri":            _qr_uri(f"QatariProp:INVOICE:{invoice_num}:{ver_code}"),
        }

        pdf_bytes = get_pdf_service().generate_invoice_pdf(context)
        return _pdf_response(pdf_bytes, f"invoice_{invoice_num}.pdf")

    except PDFGenerationError as exc:
        logger.error("Invoice PDF failed: %s", exc)
        return Response(status_code=500)
    except AuthorizationError as exc:
        logger.warning("Invoice auth violation: %s", exc)
        return Response(status_code=403)


# ---------------------------------------------------------------------------
# Payment Receipt PDF
# ---------------------------------------------------------------------------

@router.get("/receipt/{payment_id}")
async def receipt_pdf(
    payment_id: int,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """
    Generate a payment receipt PDF.

    Tenant isolation via payment_repository.get_by_id().
    """
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        payment = container.payment_repository.get_by_id(payment_id)
        if not payment:
            return Response(status_code=404)

        contract  = container.contract_repository.get_by_id(payment.contract_id)
        property_ = container.property_repository.get_by_id(payment.property_id)
        tenant    = container.tenant_repository.get_by_id(payment.tenant_id)
        ver_code  = _verification_code(f"receipt:{payment.id}")

        context = {
            "payment":           payment,
            "contract":          contract,
            "property":          property_,
            "tenant":            tenant,
            "verification_code": ver_code,
            "qr_uri":            _qr_uri(f"QatariProp:RECEIPT:{payment.id}:{ver_code}"),
        }

        pdf_bytes = get_pdf_service().generate_receipt_pdf(context)
        return _pdf_response(pdf_bytes, f"receipt_{payment.id}.pdf")

    except PDFGenerationError as exc:
        logger.error("Receipt PDF failed: %s", exc)
        return Response(status_code=500)
    except AuthorizationError as exc:
        logger.warning("Receipt auth violation: %s", exc)
        return Response(status_code=403)


# ---------------------------------------------------------------------------
# Tenant Statement PDF
# ---------------------------------------------------------------------------

@router.get("/tenant/{tenant_id}/statement")
async def tenant_statement_pdf(
    tenant_id: int,
    request: Request,
    months: int = 12,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """
    Generate a tenant financial statement PDF.

    tenant_repository.get_by_id() enforces ownership via TenantContext.
    """
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        # Returns None if tenant doesn't belong to current owner
        tenant = container.tenant_repository.get_by_id(tenant_id)
        if not tenant:
            return Response(status_code=404)

        from datetime import datetime
        now          = datetime.utcnow()
        period_end   = now.date()
        period_start = date(period_end.year, period_end.month, 1) - timedelta(days=30 * (months - 1))

        payments = (
            container.payment_repository.list_by_tenant(tenant_id)
            if hasattr(container.payment_repository, "list_by_tenant")
            else []
        )

        total_paid      = sum(Decimal(str(p.amount)) for p in payments if getattr(p, "status", "") == "paid")
        total_invoiced  = sum(Decimal(str(p.amount)) for p in payments)
        outstanding     = total_invoiced - total_paid

        transactions = []
        running = Decimal("0")
        for p in payments:
            amt = Decimal(str(p.amount))
            running += amt
            transactions.append({
                "date":            getattr(p, "payment_date", getattr(p, "created_at", now)),
                "description":     getattr(p, "description", "إيجار / Rent"),
                "debit":           amt if getattr(p, "status", "") != "paid" else None,
                "credit":          amt if getattr(p, "status", "") == "paid" else None,
                "running_balance": running,
                "status":          getattr(p, "status", "pending"),
            })

        context = {
            "tenant":              tenant,
            "period_start":        period_start,
            "period_end":          period_end,
            "currency":            "QAR",
            "total_invoiced":      total_invoiced,
            "total_paid":          total_paid,
            "outstanding_balance": outstanding,
            "payment_count":       len(payments),
            "transactions":        transactions,
        }

        pdf_bytes = get_pdf_service().generate_tenant_statement_pdf(context)
        return _pdf_response(pdf_bytes, f"statement_{tenant.reference_code}.pdf")

    except PDFGenerationError as exc:
        logger.error("Tenant statement PDF failed: %s", exc)
        return Response(status_code=500)
    except AuthorizationError as exc:
        logger.warning("Tenant statement auth violation: %s", exc)
        return Response(status_code=403)


# ---------------------------------------------------------------------------
# Property Report PDF
# ---------------------------------------------------------------------------

@router.get("/property/{property_id}/report")
async def property_report_pdf(
    property_id: int,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """
    Generate a comprehensive property report PDF.

    property_repository.get_by_id() enforces ownership via TenantContext.
    """
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        prop = container.property_repository.get_by_id(property_id)
        if not prop:
            return Response(status_code=404)

        contracts = (
            container.contract_repository.list_by_property(property_id)
            if hasattr(container.contract_repository, "list_by_property")
            else []
        )
        active_contracts = [c for c in contracts if c.status == "active"]
        occupancy_rate   = 100 if active_contracts else 0

        payments = (
            container.payment_repository.list_by_property(property_id)
            if hasattr(container.payment_repository, "list_by_property")
            else []
        )
        total_revenue = sum(
            Decimal(str(p.amount)) for p in payments
            if getattr(p, "status", "") == "paid"
        )

        maintenance = (
            container.maintenance_repository.list_by_property(property_id)
            if hasattr(container.maintenance_repository, "list_by_property")
            else []
        )

        context = {
            "property":         prop,
            "total_revenue":    total_revenue,
            "occupancy_rate":   occupancy_rate,
            "total_contracts":  len(contracts),
            "contracts": [{
                "contract_number": c.contract_number,
                "tenant_name":     f"Tenant #{c.tenant_id}",
                "start_date":      c.start_date,
                "end_date":        c.end_date,
                "annual_value":    c.monthly_rent_amount * 12,
                "status":          c.status,
            } for c in contracts],
            "maintenance_summary": {
                "total":      len(maintenance),
                "completed":  sum(1 for m in maintenance if getattr(m, "status", "") == "completed"),
                "pending":    sum(1 for m in maintenance if getattr(m, "status", "") == "pending"),
                "emergency":  sum(1 for m in maintenance if getattr(m, "priority", "") == "emergency"),
                "total_cost": sum(Decimal(str(getattr(m, "estimated_cost", 0) or 0)) for m in maintenance),
                "avg_days":   0,
            },
        }

        pdf_bytes = get_pdf_service().generate_property_report_pdf(context)
        return _pdf_response(pdf_bytes, f"property_report_{prop.reference_code}.pdf")

    except PDFGenerationError as exc:
        logger.error("Property report PDF failed: %s", exc)
        return Response(status_code=500)
    except AuthorizationError as exc:
        logger.warning("Property report auth violation: %s", exc)
        return Response(status_code=403)


# ---------------------------------------------------------------------------
# Owner Financial Statement PDF
# ---------------------------------------------------------------------------

@router.get("/owner/statement")
async def owner_statement_pdf(
    request: Request,
    months: int = 12,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """
    Generate an owner-level financial statement PDF.

    All property data is automatically scoped to the current owner
    via property_service.list_properties() → repository → TenantContext.
    """
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        from datetime import datetime
        now          = datetime.utcnow()
        period_end   = now.date()
        period_start = date(period_end.year, period_end.month, 1) - timedelta(days=30 * (months - 1))

        props, total_props = container.property_service.list_properties(
            current_user, page=1, page_size=500
        )
        active = [p for p in props if getattr(p, "status", "") == "occupied"]

        revenue_rows       = []
        total_monthly_rent = Decimal("0")

        for p in props:
            monthly = Decimal(str(p.monthly_rent_amount))
            total_monthly_rent += monthly
            revenue_rows.append({
                "property_name": p.name,
                "property_ref":  p.reference_code,
                "tenant_name":   "—",
                "monthly_rent":  monthly,
                "collected":     monthly if p.status == "occupied" else Decimal("0"),
                "outstanding":   Decimal("0"),
                "status":        p.status,
            })

        total_revenue = sum(r["collected"] for r in revenue_rows)

        context = {
            "owner":               current_user,
            "period_start":        period_start,
            "period_end":          period_end,
            "currency":            "QAR",
            "total_properties":    total_props,
            "occupied_properties": len(active),
            "occupancy_rate":      (len(active) / max(1, total_props)) * 100,
            "total_revenue":       total_revenue,
            "total_monthly_rent":  total_monthly_rent,
            "total_collected":     Decimal("0"),
            "total_outstanding":   Decimal("0"),
            "revenue_rows":        revenue_rows,
            "expenses":            [],
            "total_expenses":      Decimal("0"),
            "net_income":          total_revenue,
        }

        pdf_bytes = get_pdf_service().generate_owner_statement_pdf(context)
        return _pdf_response(pdf_bytes, "owner_statement.pdf")

    except PDFGenerationError as exc:
        logger.error("Owner statement PDF failed: %s", exc)
        return Response(status_code=500)


# ---------------------------------------------------------------------------
# Maintenance Report PDF
# ---------------------------------------------------------------------------

@router.get("/maintenance/report")
async def maintenance_report_pdf(
    request: Request,
    months: int = 3,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """
    Generate a maintenance summary report PDF.

    Maintenance data is automatically tenant-scoped via the service →
    repository → TenantContext chain.
    """
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        from datetime import datetime
        now          = datetime.utcnow()
        period_end   = now.date()
        period_start = period_end - timedelta(days=30 * months)

        requests, _ = (
            container.maintenance_service.list_requests(current_user, page=1, page_size=500)
            if hasattr(container.maintenance_service, "list_requests")
            else ([], 0)
        )

        context = {
            "period_start":   period_start,
            "period_end":     period_end,
            "currency":       "QAR",
            "total_requests": len(requests),
            "completed":      sum(1 for r in requests if getattr(r, "status", "") == "completed"),
            "in_progress":    sum(1 for r in requests if getattr(r, "status", "") == "in_progress"),
            "emergency":      sum(1 for r in requests if getattr(r, "priority", "") == "emergency"),
            "total_cost":     sum(Decimal(str(getattr(r, "estimated_cost", 0) or 0)) for r in requests),
            "requests": [{
                "property_name":  getattr(r, "property_name", "—"),
                "reference_code": getattr(r, "reference_code", "—"),
                "description":    getattr(r, "description", "—"),
                "priority":       getattr(r, "priority", "medium"),
                "created_at":     getattr(r, "created_at", now),
                "cost":           getattr(r, "estimated_cost", None),
                "status":         getattr(r, "status", "pending"),
            } for r in requests],
        }

        pdf_bytes = get_pdf_service().generate_maintenance_report_pdf(context)
        return _pdf_response(pdf_bytes, "maintenance_report.pdf")

    except PDFGenerationError as exc:
        logger.error("Maintenance report PDF failed: %s", exc)
        return Response(status_code=500)
