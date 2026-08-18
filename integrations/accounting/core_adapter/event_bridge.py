"""
integrations/accounting/core_adapter/event_bridge.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Accounting Event Bridge (Async / Queue-based).
ADDITIVE — zero changes to existing code.

Bridges QatariProp domain events → accounting sync operations.
Uses an in-process async queue; swap for Celery/Redis in production.
"""
from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from enum import Enum
from typing import Any, Callable, Optional
import uuid

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Event Types
# ---------------------------------------------------------------------------

class AccountingEventType(str, Enum):
    PAYMENT_RECEIVED     = "payment_received"
    INVOICE_CREATED      = "invoice_created"
    CONTRACT_SIGNED      = "contract_signed"
    CONTRACT_TERMINATED  = "contract_terminated"
    EXPENSE_RECORDED     = "expense_recorded"
    TENANT_ONBOARDED     = "tenant_onboarded"
    REFUND_ISSUED        = "refund_issued"
    RECONCILIATION_RUN   = "reconciliation_run"


@dataclass
class AccountingEvent:
    """Immutable event record from QatariProp to accounting layer."""
    event_id:   str = field(default_factory=lambda: str(uuid.uuid4()))
    event_type: AccountingEventType = AccountingEventType.PAYMENT_RECEIVED
    payload:    dict = field(default_factory=dict)
    source:     str = "qatariprop"
    created_at: datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    retry_count: int = 0
    processed:  bool = False
    error:      Optional[str] = None

    def to_dict(self) -> dict:
        return {
            "event_id":   self.event_id,
            "event_type": self.event_type.value,
            "payload":    self.payload,
            "source":     self.source,
            "created_at": self.created_at.isoformat(),
            "retry_count": self.retry_count,
            "processed":  self.processed,
            "error":      self.error,
        }


# ---------------------------------------------------------------------------
# Reconciliation Layer
# ---------------------------------------------------------------------------

@dataclass
class ReconciliationRecord:
    """Audit-safe reconciliation match between QatariProp and external system."""
    reconciliation_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    qatariprop_ref:    str = ""     # e.g. "payment_123"
    external_ref:      str = ""     # e.g. "QBO_INV_456"
    provider:          str = ""
    amount:            Decimal = Decimal("0")
    currency:          str = "QAR"
    status:            str = "matched"  # matched | unmatched | discrepancy
    discrepancy_amount: Optional[Decimal] = None
    notes:             Optional[str] = None
    reconciled_at:     datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))

    def to_dict(self) -> dict:
        return {
            "reconciliation_id":   self.reconciliation_id,
            "qatariprop_ref":      self.qatariprop_ref,
            "external_ref":        self.external_ref,
            "provider":            self.provider,
            "amount":              str(self.amount),
            "currency":            self.currency,
            "status":              self.status,
            "discrepancy_amount":  str(self.discrepancy_amount) if self.discrepancy_amount else None,
            "notes":               self.notes,
            "reconciled_at":       self.reconciled_at.isoformat(),
        }


# ---------------------------------------------------------------------------
# Event Bridge
# ---------------------------------------------------------------------------

EventHandler = Callable[[AccountingEvent], Any]


class AccountingEventBridge:
    """
    Async event bridge: QatariProp events → accounting providers.
    Implements observer pattern — handlers registered per event type.
    Queue-based processing ensures non-blocking operation.
    """

    def __init__(self, max_queue_size: int = 1000):
        self._handlers:     dict[AccountingEventType, list[EventHandler]] = {}
        self._event_log:    list[AccountingEvent] = []
        self._recon_log:    list[ReconciliationRecord] = []
        self._queue:        asyncio.Queue = asyncio.Queue(maxsize=max_queue_size)
        self._running:      bool = False
        self._stats = {"processed": 0, "failed": 0, "queued": 0}

    #  Handler Registration 

    def register(
        self,
        event_type: AccountingEventType,
        handler: EventHandler,
    ) -> None:
        """Register a handler for an event type. Multiple handlers supported."""
        if event_type not in self._handlers:
            self._handlers[event_type] = []
        self._handlers[event_type].append(handler)
        logger.info(
            "[EventBridge] Registered handler for %s: %s",
            event_type.value, getattr(handler, "__name__", str(handler)),
        )

    #  Event Publishing 

    def publish(
        self,
        event_type: AccountingEventType,
        payload: dict,
        source: str = "qatariprop",
    ) -> AccountingEvent:
        """
        Publish an accounting event (sync).
        Dispatches immediately to registered handlers (sync mode).
        """
        event = AccountingEvent(
            event_type=event_type,
            payload=payload,
            source=source,
        )
        self._event_log.append(event)
        self._stats["queued"] += 1
        self._dispatch(event)
        return event

    async def publish_async(
        self,
        event_type: AccountingEventType,
        payload: dict,
        source: str = "qatariprop",
    ) -> AccountingEvent:
        """Publish event asynchronously via queue."""
        event = AccountingEvent(
            event_type=event_type,
            payload=payload,
            source=source,
        )
        self._event_log.append(event)
        await self._queue.put(event)
        self._stats["queued"] += 1
        return event

    async def process_queue(self) -> None:
        """Process all queued events. Call from background task."""
        self._running = True
        logger.info("[EventBridge] Queue processor started")
        while self._running:
            try:
                event = await asyncio.wait_for(self._queue.get(), timeout=1.0)
                self._dispatch(event)
                self._queue.task_done()
            except asyncio.TimeoutError:
                continue
            except Exception as exc:
                logger.error("[EventBridge] Queue processor error: %s", exc)

    def _dispatch(self, event: AccountingEvent) -> None:
        handlers = self._handlers.get(event.event_type, [])
        if not handlers:
            logger.debug("[EventBridge] No handlers for %s", event.event_type.value)
            event.processed = True
            return
        for handler in handlers:
            try:
                handler(event)
                event.processed = True
                self._stats["processed"] += 1
            except Exception as exc:
                event.error = str(exc)
                event.retry_count += 1
                self._stats["failed"] += 1
                logger.error(
                    "[EventBridge] Handler %s failed for event %s: %s",
                    getattr(handler, "__name__", "?"), event.event_id, exc,
                )

    #  Reconciliation 

    def record_reconciliation(
        self,
        qatariprop_ref: str,
        external_ref: str,
        provider: str,
        amount: Decimal,
        currency: str = "QAR",
        status: str = "matched",
        discrepancy: Optional[Decimal] = None,
    ) -> ReconciliationRecord:
        """Record a reconciliation match in the audit log."""
        rec = ReconciliationRecord(
            qatariprop_ref=qatariprop_ref,
            external_ref=external_ref,
            provider=provider,
            amount=amount,
            currency=currency,
            status=status,
            discrepancy_amount=discrepancy,
        )
        self._recon_log.append(rec)
        logger.info(
            "[EventBridge] Reconciliation %s: %s ↔ %s [%s]",
            rec.reconciliation_id, qatariprop_ref, external_ref, status,
        )
        return rec

    def get_reconciliation_report(self) -> dict:
        matched    = [r for r in self._recon_log if r.status == "matched"]
        unmatched  = [r for r in self._recon_log if r.status == "unmatched"]
        discrepant = [r for r in self._recon_log if r.status == "discrepancy"]
        return {
            "total":          len(self._recon_log),
            "matched":        len(matched),
            "unmatched":      len(unmatched),
            "discrepancies":  len(discrepant),
            "unmatched_refs": [r.qatariprop_ref for r in unmatched],
            "discrepant_refs": [
                {"ref": r.qatariprop_ref, "diff": str(r.discrepancy_amount)}
                for r in discrepant
            ],
        }

    #  Monitoring 

    def get_stats(self) -> dict:
        return {
            **self._stats,
            "queue_size":      self._queue.qsize(),
            "event_log_size":  len(self._event_log),
            "recon_log_size":  len(self._recon_log),
            "registered_handlers": {
                k.value: len(v) for k, v in self._handlers.items()
            },
        }

    def get_failed_events(self) -> list[dict]:
        return [e.to_dict() for e in self._event_log if e.error is not None]


# ---------------------------------------------------------------------------
# Singleton bridge instance (module-level, no core coupling)
# ---------------------------------------------------------------------------

_bridge_instance: Optional[AccountingEventBridge] = None


def get_accounting_bridge() -> AccountingEventBridge:
    """Get or create the singleton bridge instance."""
    global _bridge_instance
    if _bridge_instance is None:
        _bridge_instance = AccountingEventBridge()
        logger.info("[EventBridge] Singleton bridge initialized")
    return _bridge_instance
