"""
presentation/web/routers/enterprise/accounting_router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Accounting Integration API Router.
ADDITIVE — zero changes to existing routers.

Provides REST endpoints for:
  - Gulf Ledger (VAT, invoices, multi-currency)
  - QuickBooks / Xero sync status
  - Reconciliation reports
  - Event bridge stats
"""
from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/accounting",
    tags=["Phase 12 — Accounting"],
)


#  Request / Response Models 

class VATCalculationRequest(BaseModel):
    amount:   float
    currency: str = "QAR"
    country:  Optional[str] = None   # auto-detected from currency if omitted

class InvoiceCreateRequest(BaseModel):
    invoice_type:  str = "rent"
    issuer_name:   str
    customer_name: str
    currency:      str = "QAR"
    amount:        float
    due_days:      int = 30
    tenant_id:     Optional[int] = None
    property_id:   Optional[int] = None

class PaymentRecordRequest(BaseModel):
    invoice_id: str
    amount:     float
    method:     str = "bank_transfer"
    reference:  Optional[str] = None

class RecognitionPlanRequest(BaseModel):
    contract_id:  str
    total_amount: float
    currency:     str = "QAR"
    start_date:   str   # YYYY-MM-DD
    end_date:     str


#  Lazy singletons (never imported at module load = no core coupling) 

def _get_gulf_vat():
    from integrations.accounting.gulf_ledger import GulfVATEngine, GCCCountry
    return GulfVATEngine(GCCCountry.QATAR)

_invoice_mgr_singleton = None

def _get_invoice_mgr():
    """
    Returns a process-wide singleton InvoiceLifecycleManager.

    BUGFIX: previously this constructed a brand-new InvoiceLifecycleManager()
    on every call, so any invoice created via POST /api/accounting/invoices
    lived only in that temporary instance's in-memory dict and vanished the
    moment the request finished — there was no way to ever retrieve it again.
    Keeping a single shared instance lets invoices created in one request be
    looked up, paid, and transitioned in later requests.
    """
    global _invoice_mgr_singleton
    if _invoice_mgr_singleton is None:
        from integrations.accounting.gulf_ledger import InvoiceLifecycleManager
        _invoice_mgr_singleton = InvoiceLifecycleManager()
    return _invoice_mgr_singleton

def _get_currency_engine():
    from integrations.accounting.gulf_ledger import MultiCurrencyEngine
    return MultiCurrencyEngine()

def _get_expense_engine():
    from integrations.accounting.gulf_ledger import ExpenseCategorizationEngine
    return ExpenseCategorizationEngine()

def _get_rev_engine():
    from integrations.accounting.gulf_ledger import RevenueRecognitionEngine
    return RevenueRecognitionEngine()

def _get_bridge():
    from integrations.accounting.core_adapter.event_bridge import get_accounting_bridge
    return get_accounting_bridge()


#  VAT Endpoints 

@router.post("/vat/calculate")
async def calculate_vat(req: VATCalculationRequest):
    """Calculate GCC-compliant VAT for a given amount and currency."""
    try:
        from integrations.accounting.gulf_ledger import (
            GulfVATEngine, GCCCurrency,
        )
        engine = GulfVATEngine.for_currency(req.currency)
        result = engine.calculate_simple(
            Decimal(str(req.amount)),
            GCCCurrency(req.currency.upper()),
        )
        return {"success": True, "calculation": result.to_dict()}
    except Exception as exc:
        logger.error("[AccountingAPI] VAT calc error: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/vat/rates")
async def get_vat_rates():
    """Return current GCC VAT rates by country."""
    return {
        "rates": {
            "QA": {"country": "Qatar",        "rate_pct": 0,  "currency": "QAR"},
            "AE": {"country": "UAE",          "rate_pct": 5,  "currency": "AED"},
            "SA": {"country": "Saudi Arabia", "rate_pct": 15, "currency": "SAR"},
            "BH": {"country": "Bahrain",      "rate_pct": 10, "currency": "BHD"},
            "KW": {"country": "Kuwait",       "rate_pct": 0,  "currency": "KWD"},
            "OM": {"country": "Oman",         "rate_pct": 5,  "currency": "OMR"},
        },
        "note": "Rates as of 2024. Subject to change per government updates.",
    }


#  Invoice Endpoints 

@router.post("/invoices")
async def create_invoice(req: InvoiceCreateRequest):
    """Create a new Gulf-compliant invoice in DRAFT state."""
    try:
        from integrations.accounting.gulf_ledger import (
            InvoiceLifecycleManager, InvoiceType, InvoiceLineItem,
            GulfVATEngine, GCCCurrency,
        )
        mgr    = _get_invoice_mgr()
        engine = GulfVATEngine.for_currency(req.currency)

        # Calculate VAT
        vat_result = engine.calculate_simple(
            Decimal(str(req.amount)),
            GCCCurrency(req.currency.upper()),
        )

        inv_type = InvoiceType(req.invoice_type)
        invoice  = mgr.create_invoice(
            invoice_type=inv_type,
            issuer_name=req.issuer_name,
            customer_name=req.customer_name,
            currency=req.currency,
            due_days=req.due_days,
        )

        # Add computed line item
        from integrations.accounting.gulf_ledger import InvoiceLineItem
        invoice.line_items.append(InvoiceLineItem(
            description=f"{inv_type.value.replace('_', ' ').title()} charge",
            quantity=Decimal("1"),
            unit_price=Decimal(str(req.amount)),
            vat_rate=vat_result.vat_rate,
        ))

        return {"success": True, "invoice": invoice.to_dict()}
    except Exception as exc:
        logger.error("[AccountingAPI] Create invoice error: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/invoices/{invoice_id}")
async def get_invoice(invoice_id: str):
    """Retrieve a previously created invoice by id."""
    mgr = _get_invoice_mgr()
    invoice = mgr.get(invoice_id)
    if not invoice:
        raise HTTPException(status_code=404, detail=f"Invoice {invoice_id} not found")
    return {"success": True, "invoice": invoice.to_dict()}


@router.get("/invoices")
async def list_invoices(status: Optional[str] = Query(None)):
    """List invoices, optionally filtered by status."""
    from integrations.accounting.gulf_ledger import InvoiceStatus
    mgr = _get_invoice_mgr()
    if status:
        invoices = mgr.list_by_status(InvoiceStatus(status))
    else:
        invoices = list(mgr._invoices.values())
    return {"success": True, "invoices": [inv.to_dict() for inv in invoices]}


@router.post("/invoices/{invoice_id}/payments")
async def record_invoice_payment(invoice_id: str, req: PaymentRecordRequest):
    """Record a payment against an existing invoice."""
    mgr = _get_invoice_mgr()
    try:
        invoice, payment = mgr.record_payment(
            invoice_id=invoice_id,
            amount=Decimal(str(req.amount)),
            method=req.method,
            reference=req.reference,
        )
        return {"success": True, "invoice": invoice.to_dict(), "payment_id": payment.payment_id}
    except KeyError:
        raise HTTPException(status_code=404, detail=f"Invoice {invoice_id} not found")
    except Exception as exc:
        logger.error("[AccountingAPI] Record payment error: %s", exc)
        raise HTTPException(status_code=400, detail=str(exc))


#  Currency Endpoints 

@router.get("/currency/convert")
async def convert_currency(
    amount:        float = Query(..., description="Amount to convert"),
    from_currency: str   = Query("QAR"),
    to_currency:   str   = Query("USD"),
):
    """Convert an amount between GCC currencies."""
    try:
        engine = _get_currency_engine()
        result = engine.convert(Decimal(str(amount)), from_currency, to_currency)
        return {
            "success":          True,
            "original":         f"{from_currency} {amount}",
            "converted":        f"{to_currency} {result.converted_amount}",
            "rate":             str(result.rate_used),
            "source":           result.rate_source,
        }
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


#  Expense Categorization 

@router.post("/expenses/categorize")
async def categorize_expense(
    description: str   = Query(...),
    amount:      float = Query(...),
    currency:    str   = Query("QAR"),
):
    """Auto-categorize an expense by description."""
    engine = _get_expense_engine()
    result = engine.categorize(description, Decimal(str(amount)), currency)
    return {"success": True, "result": result.to_dict()}


#  Revenue Recognition 

@router.post("/revenue/recognition-plan")
async def create_recognition_plan(req: RecognitionPlanRequest):
    """Build a revenue recognition plan for a rental contract."""
    try:
        engine = _get_rev_engine()
        plan   = engine.build_rental_plan(
            contract_id=req.contract_id,
            total_rent=Decimal(str(req.total_amount)),
            currency=req.currency,
            start_date=date.fromisoformat(req.start_date),
            end_date=date.fromisoformat(req.end_date),
        )
        return {"success": True, "plan": plan.to_dict()}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc))


#  Event Bridge Stats 

@router.get("/events/stats")
async def get_event_stats():
    """Get accounting event bridge statistics."""
    bridge = _get_bridge()
    return {"success": True, "stats": bridge.get_stats()}


@router.get("/events/failed")
async def get_failed_events():
    """Get list of failed accounting sync events for retry."""
    bridge = _get_bridge()
    return {"success": True, "failed_events": bridge.get_failed_events()}


@router.get("/reconciliation/report")
async def get_reconciliation_report():
    """Get reconciliation audit report."""
    bridge = _get_bridge()
    return {"success": True, "report": bridge.get_reconciliation_report()}


#  Provider Health 

@router.get("/providers/status")
async def get_provider_status():
    """Check connectivity status of all configured accounting providers."""
    statuses = {}
    try:
        from infrastructure.accounting.quickbooks import QuickBooksConnector
        from infrastructure.accounting.xero import XeroConnector
        import os
        qbo = QuickBooksConnector(0, {
            "realm_id": os.environ.get("QBO_REALM_ID", ""),
            "access_token": os.environ.get("QBO_ACCESS_TOKEN", ""),
        })
        statuses["quickbooks"] = qbo.test_connection()
    except Exception as exc:
        statuses["quickbooks"] = {"connected": False, "error": str(exc)}

    try:
        from infrastructure.accounting.xero import XeroConnector
        import os
        xero = XeroConnector(0, {
            "xero_tenant_id": os.environ.get("XERO_TENANT_ID", ""),
            "access_token": os.environ.get("XERO_ACCESS_TOKEN", ""),
        })
        statuses["xero"] = xero.test_connection()
    except Exception as exc:
        statuses["xero"] = {"connected": False, "error": str(exc)}

    statuses["gulf_ledger"] = {"connected": True, "note": "Built-in engine — always available"}
    return {"success": True, "providers": statuses}
