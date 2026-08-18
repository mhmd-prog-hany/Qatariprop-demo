"""
infrastructure/accounting/xero.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Xero Accounting Connector.
ADDITIVE — no existing code modified.
"""
from __future__ import annotations

import logging
import os
import time

from infrastructure.accounting.connector_base import (
    AccountingConnector, AccountingCustomer, AccountingInvoice,
    AccountingProvider, SyncDirection, SyncResult,
)

logger = logging.getLogger(__name__)

XERO_CLIENT_ID = os.environ.get("XERO_CLIENT_ID", "")
XERO_CLIENT_SECRET = os.environ.get("XERO_CLIENT_SECRET", "")
XERO_BASE_URL = "https://api.xero.com/api.xro/2.0"


class XeroConnector(AccountingConnector):
    """Xero accounting integration connector."""

    provider = AccountingProvider.XERO
    sync_direction = SyncDirection.PUSH

    def __init__(self, owner_id: int, config: dict):
        super().__init__(owner_id, config)
        self._tenant_id = config.get("xero_tenant_id", "")
        self._access_token = config.get("access_token", "")

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self._access_token}",
            "Xero-tenant-id": self._tenant_id,
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

    def test_connection(self) -> dict:
        if not self._access_token:
            return {"connected": False, "error": "Missing Xero access_token"}
        try:
            import httpx
            resp = httpx.get(
                f"{XERO_BASE_URL}/Organisation",
                headers=self._headers(),
                timeout=10,
            )
            if resp.status_code == 200:
                orgs = resp.json().get("Organisations", [])
                name = orgs[0].get("Name", "") if orgs else ""
                return {"connected": True, "organisation": name}
            return {"connected": False, "error": f"HTTP {resp.status_code}"}
        except Exception as exc:
            return {"connected": False, "error": str(exc)}

    def push_customer(self, customer: AccountingCustomer) -> SyncResult:
        t0 = time.monotonic()
        if not self._access_token:
            return SyncResult(
                success=False, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="contact", error_message="Xero not configured",
            )
        payload = {
            "Name": customer.name,
            "EmailAddress": customer.email or "",
            "Phones": [{"PhoneType": "MOBILE", "PhoneNumber": customer.phone or ""}],
        }
        try:
            import httpx
            resp = httpx.post(
                f"{XERO_BASE_URL}/Contacts",
                headers=self._headers(),
                json={"Contacts": [payload]},
                timeout=15,
            )
            duration_ms = round((time.monotonic() - t0) * 1000)
            if resp.status_code in (200, 201):
                contacts = resp.json().get("Contacts", [])
                ext_id = contacts[0].get("ContactID", "") if contacts else ""
                return SyncResult(
                    success=True, provider=self.provider, direction=SyncDirection.PUSH,
                    entity_type="contact", records_synced=1,
                    external_ids=[ext_id], duration_ms=duration_ms,
                )
            return SyncResult(
                success=False, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="contact", error_message=f"HTTP {resp.status_code}",
                duration_ms=duration_ms,
            )
        except Exception as exc:
            return SyncResult(
                success=False, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="contact", error_message=str(exc),
            )

    def push_invoice(self, invoice: AccountingInvoice) -> SyncResult:
        t0 = time.monotonic()
        if not self._access_token:
            return SyncResult(
                success=False, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="invoice", error_message="Xero not configured",
            )
        xero_invoice = {
            "Type": "ACCREC",
            "Contact": {"ContactID": invoice.customer_id},
            "InvoiceNumber": invoice.invoice_number,
            "DueDate": invoice.due_date,
            "LineItems": [
                {
                    "Description": item.get("description", "Rent"),
                    "Quantity": 1,
                    "UnitAmount": float(invoice.amount),
                }
                for item in (invoice.line_items or [{"description": "Rent"}])
            ],
            "CurrencyCode": invoice.currency,
            "Status": "SUBMITTED",
        }
        try:
            import httpx
            resp = httpx.post(
                f"{XERO_BASE_URL}/Invoices",
                headers=self._headers(),
                json={"Invoices": [xero_invoice]},
                timeout=15,
            )
            duration_ms = round((time.monotonic() - t0) * 1000)
            if resp.status_code in (200, 201):
                invoices = resp.json().get("Invoices", [])
                ext_id = invoices[0].get("InvoiceID", "") if invoices else ""
                return SyncResult(
                    success=True, provider=self.provider, direction=SyncDirection.PUSH,
                    entity_type="invoice", records_synced=1,
                    external_ids=[ext_id], duration_ms=duration_ms,
                )
            return SyncResult(
                success=False, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="invoice", error_message=f"HTTP {resp.status_code}",
                duration_ms=duration_ms,
            )
        except Exception as exc:
            return SyncResult(
                success=False, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="invoice", error_message=str(exc),
            )

    def push_payment(self, payment_data: dict) -> SyncResult:
        if not self._access_token:
            return SyncResult(
                success=False, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="payment", error_message="Xero not configured",
            )
        t0 = time.monotonic()
        xero_payment = {
            "Invoice": {"InvoiceID": payment_data.get("invoice_external_id", "")},
            "Account": {"Code": payment_data.get("account_code", "090")},
            "Date": payment_data.get("paid_date", ""),
            "Amount": float(payment_data.get("amount", 0)),
            "Reference": payment_data.get("reference", ""),
        }
        try:
            import httpx
            resp = httpx.put(
                f"{XERO_BASE_URL}/Payments",
                headers=self._headers(),
                json={"Payments": [xero_payment]},
                timeout=15,
            )
            duration_ms = round((time.monotonic() - t0) * 1000)
            success = resp.status_code in (200, 201)
            return SyncResult(
                success=success, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="payment",
                records_synced=1 if success else 0,
                error_message=None if success else f"HTTP {resp.status_code}",
                duration_ms=duration_ms,
            )
        except Exception as exc:
            return SyncResult(
                success=False, provider=self.provider, direction=SyncDirection.PUSH,
                entity_type="payment", error_message=str(exc),
            )
