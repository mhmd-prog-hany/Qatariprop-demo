"""
integrations/accounting/gulf_ledger/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Gulf Accounting Engine — Public API.
ADDITIVE — zero changes to existing code.
"""
from integrations.accounting.gulf_ledger.vat_engine import (
    GulfVATEngine, GCCCountry, GCCCurrency, VATLineItem, VATCalculation, VATReturn,
)
from integrations.accounting.gulf_ledger.invoice_lifecycle import (
    InvoiceLifecycleManager, GulfInvoice, InvoiceStatus, InvoiceType,
    InvoiceLineItem, InvoicePayment,
)
from integrations.accounting.gulf_ledger.multicurrency import (
    MultiCurrencyEngine, ExpenseCategorizationEngine,
    CategorizedExpense, Currency, ExpenseCategory,
)
from integrations.accounting.gulf_ledger.revenue_recognition import (
    RevenueRecognitionEngine, RevenueRecognitionPlan, RevenueType, RecognitionMethod,
)

__all__ = [
    "GulfVATEngine", "GCCCountry", "GCCCurrency", "VATLineItem", "VATCalculation", "VATReturn",
    "InvoiceLifecycleManager", "GulfInvoice", "InvoiceStatus", "InvoiceType",
    "InvoiceLineItem", "InvoicePayment",
    "MultiCurrencyEngine", "ExpenseCategorizationEngine",
    "CategorizedExpense", "Currency", "ExpenseCategory",
    "RevenueRecognitionEngine", "RevenueRecognitionPlan", "RevenueType", "RecognitionMethod",
]
