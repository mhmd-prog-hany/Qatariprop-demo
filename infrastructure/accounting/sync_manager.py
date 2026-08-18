"""
infrastructure/accounting/sync_manager.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Accounting Sync Manager with retry, scheduling, and audit.
ADDITIVE — no existing code modified.
"""
from __future__ import annotations

import logging
import time

from infrastructure.accounting.connector_base import (
    AccountingConnector, AccountingProvider, SyncResult,
    NullAccountingConnector,
)

logger = logging.getLogger(__name__)

MAX_RETRIES = 3
RETRY_DELAY_SECONDS = [1, 5, 30]


class AccountingSyncManager:
    """
    Orchestrates sync operations with retry logic, scheduling, and audit logging.
    """

    def __init__(self, connector: AccountingConnector):
        self._connector = connector

    def sync_with_retry(
        self,
        operation: str,
        payload,
        max_retries: int = MAX_RETRIES,
    ) -> SyncResult:
        """Execute a sync operation with exponential backoff retry."""
        last_result = None
        for attempt in range(max_retries):
            try:
                if operation == "push_customer":
                    result = self._connector.push_customer(payload)
                elif operation == "push_invoice":
                    result = self._connector.push_invoice(payload)
                elif operation == "push_payment":
                    result = self._connector.push_payment(payload)
                else:
                    raise ValueError(f"Unknown operation: {operation}")

                if result.success:
                    logger.info(
                        "[Phase12] Sync success: op=%s attempt=%d provider=%s",
                        operation, attempt + 1, self._connector.provider.value,
                    )
                    return result

                last_result = result
                if attempt < max_retries - 1:
                    delay = RETRY_DELAY_SECONDS[min(attempt, len(RETRY_DELAY_SECONDS) - 1)]
                    logger.warning(
                        "[Phase12] Sync attempt %d failed, retrying in %ds: %s",
                        attempt + 1, delay, result.error_message,
                    )
                    time.sleep(delay)

            except Exception as exc:
                last_result = SyncResult(
                    success=False,
                    provider=self._connector.provider,
                    direction=self._connector.sync_direction,
                    entity_type=operation,
                    error_message=str(exc),
                )
                logger.error("[Phase12] Sync exception attempt %d: %s", attempt + 1, exc)

        logger.error(
            "[Phase12] Sync FAILED after %d attempts: op=%s", max_retries, operation
        )
        return last_result

    @staticmethod
    def get_connector(
        owner_id: int,
        provider: AccountingProvider,
        config: dict,
    ) -> AccountingConnector:
        """Factory — return the appropriate connector for a given provider."""
        if provider == AccountingProvider.QUICKBOOKS:
            from infrastructure.accounting.quickbooks import QuickBooksConnector
            return QuickBooksConnector(owner_id, config)
        elif provider == AccountingProvider.XERO:
            from infrastructure.accounting.xero import XeroConnector
            return XeroConnector(owner_id, config)
        else:
            logger.info(
                "[Phase12] Provider %s: using NullConnector (not yet implemented)",
                provider.value,
            )
            return NullAccountingConnector(owner_id, config)

    def test_all_providers(self) -> dict:
        """Quick connectivity test — used by admin health dashboard."""
        results = {}
        for provider in AccountingProvider:
            try:
                connector = self.get_connector(1, provider, {})
                results[provider.value] = connector.test_connection()
            except Exception as exc:
                results[provider.value] = {"connected": False, "error": str(exc)}
        return results
