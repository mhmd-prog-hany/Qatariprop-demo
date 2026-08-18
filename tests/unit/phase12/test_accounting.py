"""tests/unit/phase12/test_accounting.py — Phase 12 Accounting tests."""
from __future__ import annotations
import pytest
from decimal import Decimal
from datetime import date
from infrastructure.accounting.connector_base import (
    AccountingConnector, AccountingCustomer, AccountingInvoice,
    AccountingProvider, SyncDirection, SyncResult, NullAccountingConnector,
    MappingRule,
)

def _make_customer() -> AccountingCustomer:
    return AccountingCustomer(
        external_id=None, name="Test Tenant", email="tenant@test.com",
        phone="+97412345678", tax_id=None, address="Doha, Qatar",
        qatariprop_tenant_id=1, qatariprop_owner_id=1,
        provider=AccountingProvider.INTERNAL,
    )

def _make_invoice() -> AccountingInvoice:
    return AccountingInvoice(
        external_id=None, invoice_number="INV-0001",
        customer_id="cust_123", amount=Decimal("5000"),
        currency="QAR", due_date=str(date.today()),
        qatariprop_payment_id=1,
    )

class TestNullConnector:
    def test_test_connection_returns_connected(self):
        conn = NullAccountingConnector(owner_id=1, config={})
        result = conn.test_connection()
        assert result["connected"] is True

    def test_push_customer_succeeds(self):
        conn = NullAccountingConnector(owner_id=1, config={})
        result = conn.push_customer(_make_customer())
        assert result.success is True
        assert result.records_synced == 1

    def test_push_invoice_succeeds(self):
        conn = NullAccountingConnector(owner_id=1, config={})
        result = conn.push_invoice(_make_invoice())
        assert result.success is True

    def test_push_payment_succeeds(self):
        conn = NullAccountingConnector(owner_id=1, config={})
        result = conn.push_payment({"reference": "PAY-001", "amount": Decimal("5000")})
        assert result.success is True

    def test_push_tax_record_not_supported(self):
        conn = NullAccountingConnector(owner_id=1, config={})
        result = conn.push_tax_record({})
        assert result.success is False

class TestSyncResult:
    def test_sync_result_to_dict(self):
        result = SyncResult(
            success=True, provider=AccountingProvider.QUICKBOOKS,
            direction=SyncDirection.PUSH, entity_type="invoice",
            records_synced=1, duration_ms=150,
        )
        d = result.to_dict()
        assert d["success"] is True
        assert d["provider"] == "quickbooks"
        assert d["direction"] == "push"

class TestSyncManager:
    def test_get_connector_quickbooks(self):
        from infrastructure.accounting.sync_manager import AccountingSyncManager
        conn = AccountingSyncManager.get_connector(1, AccountingProvider.QUICKBOOKS, {})
        from infrastructure.accounting.quickbooks import QuickBooksConnector
        assert isinstance(conn, QuickBooksConnector)

    def test_get_connector_xero(self):
        from infrastructure.accounting.sync_manager import AccountingSyncManager
        conn = AccountingSyncManager.get_connector(1, AccountingProvider.XERO, {})
        from infrastructure.accounting.xero import XeroConnector
        assert isinstance(conn, XeroConnector)

    def test_get_connector_unknown_returns_null(self):
        from infrastructure.accounting.sync_manager import AccountingSyncManager
        conn = AccountingSyncManager.get_connector(1, AccountingProvider.INTERNAL, {})
        assert isinstance(conn, NullAccountingConnector)

    def test_sync_with_retry_succeeds_first_attempt(self):
        from infrastructure.accounting.sync_manager import AccountingSyncManager
        conn = NullAccountingConnector(owner_id=1, config={})
        manager = AccountingSyncManager(connector=conn)
        result = manager.sync_with_retry("push_customer", _make_customer())
        assert result.success is True

    def test_mapping_rule_apply_transform_uppercase(self):
        conn = NullAccountingConnector(owner_id=1, config={})
        rules = [MappingRule("name", "DisplayName", transform="uppercase")]
        result = conn._apply_mapping({"name": "test tenant"}, rules)
        assert result["DisplayName"] == "TEST TENANT"

    def test_mapping_rule_truncate(self):
        conn = NullAccountingConnector(owner_id=1, config={})
        rules = [MappingRule("name", "ShortName", transform="truncate:5")]
        result = conn._apply_mapping({"name": "long company name"}, rules)
        assert result["ShortName"] == "long "
