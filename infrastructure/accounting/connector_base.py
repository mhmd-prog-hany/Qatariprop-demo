"""
infrastructure/accounting/connector_base.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Accounting Connector Framework.
ADDITIVE — no existing code modified.

Provides base class for QuickBooks, Xero, ERPNext, Odoo,
and regional Gulf accounting system integrations.
"""
from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


class AccountingProvider(str, Enum):
    QUICKBOOKS = "quickbooks"
    XERO = "xero"
    ERPNEXT = "erpnext"
    ODOO = "odoo"
    INTERNAL = "internal"
    # Gulf-specific
    BAYAN_ERP = "bayan_erp"        # Popular in Qatar
    NETSUITE_ME = "netsuite_me"    # ME region NetSuite
    SAGE_ME = "sage_me"


class SyncDirection(str, Enum):
    PUSH = "push"    # QatariProp → Accounting
    PULL = "pull"    # Accounting → QatariProp
    BIDIRECTIONAL = "bidirectional"


@dataclass
class AccountingCustomer:
    """Unified customer record across all accounting platforms."""
    external_id: Optional[str]
    name: str
    email: Optional[str]
    phone: Optional[str]
    tax_id: Optional[str]
    address: Optional[str]
    qatariprop_tenant_id: int
    qatariprop_owner_id: int
    provider: AccountingProvider


@dataclass
class AccountingInvoice:
    """Unified invoice record across all accounting platforms."""
    external_id: Optional[str]
    invoice_number: str
    customer_id: str
    amount: Decimal
    currency: str
    due_date: str
    line_items: list[dict] = field(default_factory=list)
    tax_amount: Decimal = Decimal("0")
    notes: Optional[str] = None
    qatariprop_payment_id: Optional[int] = None
    provider: AccountingProvider = AccountingProvider.INTERNAL


@dataclass
class SyncResult:
    """Result of a sync operation."""
    success: bool
    provider: AccountingProvider
    direction: SyncDirection
    entity_type: str
    records_synced: int = 0
    records_failed: int = 0
    error_message: Optional[str] = None
    external_ids: list[str] = field(default_factory=list)
    duration_ms: int = 0
    timestamp: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "provider": self.provider.value,
            "direction": self.direction.value,
            "entity_type": self.entity_type,
            "records_synced": self.records_synced,
            "records_failed": self.records_failed,
            "error_message": self.error_message,
            "duration_ms": self.duration_ms,
            "timestamp": self.timestamp.isoformat(),
        }


@dataclass
class MappingRule:
    """Field mapping rule between QatariProp and accounting system."""
    source_field: str
    target_field: str
    transform: Optional[str] = None  # "uppercase", "truncate:50", etc.
    required: bool = True


class AccountingConnector(ABC):
    """
    Abstract base class for all accounting integrations.
    Subclass this to add new providers (ERPNext, Odoo, regional systems).
    """

    provider: AccountingProvider
    sync_direction: SyncDirection = SyncDirection.PUSH

    def __init__(self, owner_id: int, config: dict):
        self.owner_id = owner_id
        self.config = config
        self._mapping_rules: list[MappingRule] = []
        self._setup_mapping_rules()

    def _setup_mapping_rules(self) -> None:
        """Override to define field mapping rules for this provider."""

    @abstractmethod
    def test_connection(self) -> dict:
        """Test API connectivity. Returns {'connected': bool, 'error': str|None}."""
        ...

    @abstractmethod
    def push_customer(self, customer: AccountingCustomer) -> SyncResult:
        """Push a customer/contact record to the accounting system."""
        ...

    @abstractmethod
    def push_invoice(self, invoice: AccountingInvoice) -> SyncResult:
        """Push an invoice to the accounting system."""
        ...

    @abstractmethod
    def push_payment(self, payment_data: dict) -> SyncResult:
        """Push a payment record to the accounting system."""
        ...

    def push_tax_record(self, tax_data: dict) -> SyncResult:
        """Push a tax record (VAT etc). Optional — not all providers support."""
        return SyncResult(
            success=False,
            provider=self.provider,
            direction=SyncDirection.PUSH,
            entity_type="tax_record",
            error_message=f"{self.provider.value} connector does not support tax records",
        )

    def reconcile(self, period_start: str, period_end: str) -> SyncResult:
        """Pull reconciliation data from accounting system."""
        return SyncResult(
            success=False,
            provider=self.provider,
            direction=SyncDirection.PULL,
            entity_type="reconciliation",
            error_message=f"{self.provider.value} reconciliation not yet implemented",
        )

    def _apply_mapping(self, source: dict, rules: list[MappingRule]) -> dict:
        """Apply field mapping rules to transform data."""
        result = {}
        for rule in rules:
            value = source.get(rule.source_field)
            if value is None and rule.required:
                logger.warning(
                    "[Phase12] Missing required field '%s' for %s mapping",
                    rule.source_field, self.provider.value,
                )
            if value is not None and rule.transform:
                value = self._transform(value, rule.transform)
            result[rule.target_field] = value
        return result

    def _transform(self, value, transform: str):
        if transform == "uppercase":
            return str(value).upper()
        if transform.startswith("truncate:"):
            n = int(transform.split(":")[1])
            return str(value)[:n]
        if transform == "str":
            return str(value)
        return value


class NullAccountingConnector(AccountingConnector):
    """
    Null connector for development/testing.
    Logs operations without actually calling any external API.
    """
    provider = AccountingProvider.INTERNAL
    sync_direction = SyncDirection.PUSH

    def test_connection(self) -> dict:
        return {"connected": True, "provider": "null", "note": "No-op connector"}

    def push_customer(self, customer: AccountingCustomer) -> SyncResult:
        logger.info("[Phase12] NullConnector: push_customer tenant=%d", customer.qatariprop_tenant_id)
        return SyncResult(
            success=True, provider=self.provider,
            direction=SyncDirection.PUSH, entity_type="customer",
            records_synced=1, external_ids=[f"null_{customer.qatariprop_tenant_id}"],
        )

    def push_invoice(self, invoice: AccountingInvoice) -> SyncResult:
        logger.info("[Phase12] NullConnector: push_invoice %s", invoice.invoice_number)
        return SyncResult(
            success=True, provider=self.provider,
            direction=SyncDirection.PUSH, entity_type="invoice",
            records_synced=1, external_ids=[f"null_{invoice.invoice_number}"],
        )

    def push_payment(self, payment_data: dict) -> SyncResult:
        logger.info("[Phase12] NullConnector: push_payment %s", payment_data.get("reference"))
        return SyncResult(
            success=True, provider=self.provider,
            direction=SyncDirection.PUSH, entity_type="payment",
            records_synced=1,
        )
