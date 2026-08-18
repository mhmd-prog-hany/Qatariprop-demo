"""
infrastructure/accounting/quickbooks.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — QuickBooks Online Connector.
ADDITIVE — no existing code modified.
"""
from __future__ import annotations

import logging
import os
import time

from infrastructure.accounting.connector_base import (
    AccountingConnector, AccountingCustomer, AccountingInvoice,
    AccountingProvider, MappingRule, SyncDirection, SyncResult,
)

logger = logging.getLogger(__name__)

QBO_CLIENT_ID = os.environ.get("QBO_CLIENT_ID", "")
QBO_CLIENT_SECRET = os.environ.get("QBO_CLIENT_SECRET", "")
QBO_SANDBOX = os.environ.get("QBO_SANDBOX", "true").lower() == "true"
QBO_BASE_URL = (
    "https://sandbox-quickbooks.api.intuit.com"
    if QBO_SANDBOX
    else "https://quickbooks.api.intuit.com"
)


class QuickBooksConnector(AccountingConnector):
    """QuickBooks Online (QBO) accounting connector."""

    provider = AccountingProvider.QUICKBOOKS
    sync_direction = SyncDirection.PUSH

    def __init__(self, owner_id: int, config: dict):
        super().__init__(owner_id, config)
        self._realm_id = config.get("realm_id", "")
        self._access_token = config.get("access_token", "")
        self._refresh_token = config.get("refresh_token", "")

    def _setup_mapping_rules(self) -> None:
        self._mapping_rules = [
            MappingRule("full_name", "DisplayName"),
            MappingRule("email", "PrimaryEmailAddr", required=False),
            MappingRule("phone", "PrimaryPhone", required=False),
        ]

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def _api_url(self, path: str) -> str:
        return f"{QBO_BASE_URL}/v3/company/{self._realm_id}/{path}"

    def test_connection(self) -> dict:
        if not self._access_token or not self._realm_id:
            return {"connected": False, "error": "Missing QBO credentials (access_token, realm_id)"}
        try:
            import httpx
            resp = httpx.get(
                self._api_url("companyinfo/" + self._realm_id),
                headers=self._headers(),
                timeout=10,
            )
            if resp.status_code == 200:
                return {"connected": True, "company": resp.json().get("CompanyInfo", {}).get("CompanyName")}
            return {"connected": False, "error": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"connected": False, "error": str(exc)}

    def push_customer(self, customer: AccountingCustomer) -> SyncResult:
        t0 = time.monotonic()
        if not self._access_token:
            return SyncResult(
                success=False, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="customer",
                error_message="QBO not configured (no access_token)",
                duration_ms=0,
            )
        payload = {
            "DisplayName": customer.name,
            "PrimaryEmailAddr": {"Address": customer.email or ""},
            "Notes": f"QatariProp tenant_id={customer.qatariprop_tenant_id}",
        }
        try:
            import httpx
            resp = httpx.post(
                self._api_url("customer"),
                headers=self._headers(),
                json={"Customer": payload},
                timeout=15,
            )
            duration_ms = round((time.monotonic() - t0) * 1000)
            if resp.status_code in (200, 201):
                ext_id = str(resp.json().get("Customer", {}).get("Id", ""))
                logger.info("[Phase12] QBO customer created: %s", ext_id)
                return SyncResult(
                    success=True, provider=self.provider,
                    direction=SyncDirection.PUSH, entity_type="customer",
                    records_synced=1, external_ids=[ext_id], duration_ms=duration_ms,
                )
            return SyncResult(
                success=False, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="customer",
                error_message=f"QBO HTTP {resp.status_code}: {resp.text[:200]}",
                duration_ms=duration_ms,
            )
        except Exception as exc:
            return SyncResult(
                success=False, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="customer",
                error_message=str(exc),
                duration_ms=round((time.monotonic() - t0) * 1000),
            )

    def push_invoice(self, invoice: AccountingInvoice) -> SyncResult:
        t0 = time.monotonic()
        if not self._access_token:
            return SyncResult(
                success=False, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="invoice",
                error_message="QBO not configured",
            )
        qbo_invoice = {
            "CustomerRef": {"value": invoice.customer_id},
            "DueDate": invoice.due_date,
            "DocNumber": invoice.invoice_number,
            "Line": [
                {
                    "Amount": float(invoice.amount),
                    "DetailType": "SalesItemLineDetail",
                    "SalesItemLineDetail": {"UnitPrice": float(invoice.amount), "Qty": 1},
                }
            ],
        }
        try:
            import httpx
            resp = httpx.post(
                self._api_url("invoice"),
                headers=self._headers(),
                json={"Invoice": qbo_invoice},
                timeout=15,
            )
            duration_ms = round((time.monotonic() - t0) * 1000)
            if resp.status_code in (200, 201):
                ext_id = str(resp.json().get("Invoice", {}).get("Id", ""))
                return SyncResult(
                    success=True, provider=self.provider,
                    direction=SyncDirection.PUSH, entity_type="invoice",
                    records_synced=1, external_ids=[ext_id], duration_ms=duration_ms,
                )
            return SyncResult(
                success=False, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="invoice",
                error_message=f"QBO HTTP {resp.status_code}",
                duration_ms=duration_ms,
            )
        except Exception as exc:
            return SyncResult(
                success=False, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="invoice",
                error_message=str(exc),
            )

    def push_payment(self, payment_data: dict) -> SyncResult:
        """Push a payment record to QBO."""
        if not self._access_token:
            return SyncResult(
                success=False, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="payment",
                error_message="QBO not configured",
            )
        t0 = time.monotonic()
        qbo_payment = {
            "CustomerRef": {"value": payment_data.get("customer_external_id", "")},
            "TotalAmt": float(payment_data.get("amount", 0)),
            "TxnDate": payment_data.get("paid_date", ""),
            "PrivateNote": payment_data.get("reference", ""),
        }
        try:
            import httpx
            resp = httpx.post(
                self._api_url("payment"),
                headers=self._headers(),
                json={"Payment": qbo_payment},
                timeout=15,
            )
            duration_ms = round((time.monotonic() - t0) * 1000)
            success = resp.status_code in (200, 201)
            return SyncResult(
                success=success, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="payment",
                records_synced=1 if success else 0,
                error_message=None if success else f"HTTP {resp.status_code}",
                duration_ms=duration_ms,
            )
        except Exception as exc:
            return SyncResult(
                success=False, provider=self.provider,
                direction=SyncDirection.PUSH, entity_type="payment",
                error_message=str(exc),
            )
