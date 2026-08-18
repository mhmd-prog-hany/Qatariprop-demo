"""
integrations/accounting/gulf_ledger/invoice_lifecycle.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 12 — Gulf Invoice Lifecycle Manager.
ADDITIVE — zero changes to existing code.

Handles the full invoice lifecycle:
  DRAFT → ISSUED → SENT → PARTIALLY_PAID → PAID → OVERDUE → CANCELLED
"""
from __future__ import annotations

import logging
import uuid
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from enum import Enum
from typing import Optional

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Invoice States
# ---------------------------------------------------------------------------

class InvoiceStatus(str, Enum):
    DRAFT           = "draft"
    ISSUED          = "issued"
    SENT            = "sent"
    PARTIALLY_PAID  = "partially_paid"
    PAID            = "paid"
    OVERDUE         = "overdue"
    DISPUTED        = "disputed"
    CANCELLED       = "cancelled"
    VOID            = "void"


class InvoiceType(str, Enum):
    RENT            = "rent"
    MAINTENANCE     = "maintenance"
    UTILITY         = "utility"
    SERVICE         = "service"
    DEPOSIT         = "deposit"
    PENALTY         = "penalty"
    CREDIT_NOTE     = "credit_note"


# Valid state transitions
_VALID_TRANSITIONS: dict[InvoiceStatus, set[InvoiceStatus]] = {
    InvoiceStatus.DRAFT:          {InvoiceStatus.ISSUED, InvoiceStatus.CANCELLED},
    InvoiceStatus.ISSUED:         {InvoiceStatus.SENT, InvoiceStatus.CANCELLED},
    InvoiceStatus.SENT:           {InvoiceStatus.PARTIALLY_PAID, InvoiceStatus.PAID,
                                   InvoiceStatus.OVERDUE, InvoiceStatus.DISPUTED,
                                   InvoiceStatus.CANCELLED},
    InvoiceStatus.PARTIALLY_PAID: {InvoiceStatus.PAID, InvoiceStatus.OVERDUE,
                                   InvoiceStatus.DISPUTED},
    InvoiceStatus.OVERDUE:        {InvoiceStatus.PARTIALLY_PAID, InvoiceStatus.PAID,
                                   InvoiceStatus.CANCELLED},
    InvoiceStatus.DISPUTED:       {InvoiceStatus.SENT, InvoiceStatus.CANCELLED},
    InvoiceStatus.PAID:           {InvoiceStatus.VOID},   # Only for corrections
    InvoiceStatus.CANCELLED:      set(),
    InvoiceStatus.VOID:           set(),
}


# ---------------------------------------------------------------------------
# Data Structures
# ---------------------------------------------------------------------------

@dataclass
class InvoiceLineItem:
    description:  str
    quantity:     Decimal
    unit_price:   Decimal
    vat_rate:     Decimal = Decimal("0")
    account_code: Optional[str] = None

    @property
    def net_amount(self) -> Decimal:
        return (self.quantity * self.unit_price).quantize(Decimal("0.01"))

    @property
    def vat_amount(self) -> Decimal:
        return (self.net_amount * self.vat_rate).quantize(Decimal("0.01"))

    @property
    def gross_amount(self) -> Decimal:
        return self.net_amount + self.vat_amount

    def to_dict(self) -> dict:
        return {
            "description":  self.description,
            "quantity":     str(self.quantity),
            "unit_price":   str(self.unit_price),
            "net_amount":   str(self.net_amount),
            "vat_rate":     str(self.vat_rate),
            "vat_amount":   str(self.vat_amount),
            "gross_amount": str(self.gross_amount),
            "account_code": self.account_code,
        }


@dataclass
class InvoicePayment:
    """Record of a payment made against an invoice."""
    payment_id:  str
    amount:      Decimal
    currency:    str
    method:      str   # "bank_transfer", "cheque", "card", "cash"
    paid_at:     datetime
    reference:   Optional[str] = None
    notes:       Optional[str] = None


@dataclass
class GulfInvoice:
    """
    Full Gulf-compliant invoice record.
    Isolated from existing payment/contract models.
    """
    invoice_id:          str = field(default_factory=lambda: str(uuid.uuid4()))
    invoice_number:      str = ""
    invoice_type:        InvoiceType = InvoiceType.RENT
    status:              InvoiceStatus = InvoiceStatus.DRAFT

    # Parties
    issuer_name:         str = ""
    issuer_vat_number:   Optional[str] = None
    issuer_cr_number:    Optional[str] = None   # Commercial Registration
    customer_name:       str = ""
    customer_vat_number: Optional[str] = None

    # Reference to QatariProp entities (read-only links)
    qatariprop_tenant_id:   Optional[int] = None
    qatariprop_property_id: Optional[int] = None
    qatariprop_contract_id: Optional[int] = None
    qatariprop_payment_id:  Optional[int] = None

    # Financials
    currency:            str = "QAR"
    line_items:          list[InvoiceLineItem] = field(default_factory=list)
    payments:            list[InvoicePayment] = field(default_factory=list)

    # Dates
    issue_date:          Optional[date] = None
    due_date:            Optional[date] = None
    service_period_start: Optional[date] = None
    service_period_end:   Optional[date] = None

    # Metadata
    notes:               Optional[str] = None
    created_at:          datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    updated_at:          datetime = field(default_factory=lambda: datetime.now(tz=timezone.utc))
    history:             list[dict] = field(default_factory=list)

    # ----------------------------------------------------------------
    # Computed properties
    # ----------------------------------------------------------------

    @property
    def subtotal(self) -> Decimal:
        return sum(item.net_amount for item in self.line_items)

    @property
    def total_vat(self) -> Decimal:
        return sum(item.vat_amount for item in self.line_items)

    @property
    def total_amount(self) -> Decimal:
        return self.subtotal + self.total_vat

    @property
    def amount_paid(self) -> Decimal:
        return sum(p.amount for p in self.payments)

    @property
    def balance_due(self) -> Decimal:
        return self.total_amount - self.amount_paid

    @property
    def is_overdue(self) -> bool:
        if self.due_date and self.status not in (
            InvoiceStatus.PAID, InvoiceStatus.CANCELLED, InvoiceStatus.VOID
        ):
            return date.today() > self.due_date
        return False

    def to_dict(self) -> dict:
        return {
            "invoice_id":        self.invoice_id,
            "invoice_number":    self.invoice_number,
            "invoice_type":      self.invoice_type.value,
            "status":            self.status.value,
            "issuer_name":       self.issuer_name,
            "issuer_vat_number": self.issuer_vat_number,
            "customer_name":     self.customer_name,
            "currency":          self.currency,
            "subtotal":          str(self.subtotal),
            "total_vat":         str(self.total_vat),
            "total_amount":      str(self.total_amount),
            "amount_paid":       str(self.amount_paid),
            "balance_due":       str(self.balance_due),
            "issue_date":        str(self.issue_date) if self.issue_date else None,
            "due_date":          str(self.due_date) if self.due_date else None,
            "is_overdue":        self.is_overdue,
            "line_items":        [item.to_dict() for item in self.line_items],
        }


# ---------------------------------------------------------------------------
# Invoice Lifecycle Manager
# ---------------------------------------------------------------------------

class InvoiceLifecycleManager:
    """
    Manages invoice state transitions and payment recording.
    100% additive — stores invoices in-memory or delegates to a repository.
    """

    def __init__(self, invoice_number_prefix: str = "INV"):
        self._prefix = invoice_number_prefix
        self._counter = 1
        self._invoices: dict[str, GulfInvoice] = {}

    #  Creation 

    def create_invoice(
        self,
        invoice_type: InvoiceType,
        issuer_name: str,
        customer_name: str,
        currency: str = "QAR",
        due_days: int = 30,
        **kwargs,
    ) -> GulfInvoice:
        """Create a new invoice in DRAFT state."""
        today = date.today()
        inv = GulfInvoice(
            invoice_number=f"{self._prefix}-{self._counter:06d}",
            invoice_type=invoice_type,
            status=InvoiceStatus.DRAFT,
            issuer_name=issuer_name,
            customer_name=customer_name,
            currency=currency,
            issue_date=today,
            due_date=today + timedelta(days=due_days),
            **{k: v for k, v in kwargs.items() if hasattr(GulfInvoice, k)},
        )
        self._counter += 1
        self._invoices[inv.invoice_id] = inv
        self._log_event(inv, "created", f"Invoice {inv.invoice_number} created as DRAFT")
        logger.info("[InvoiceLifecycle] Created invoice %s", inv.invoice_number)
        return inv

    #  State transitions 

    def transition(
        self,
        invoice_id: str,
        new_status: InvoiceStatus,
        actor: str = "system",
        note: str = "",
    ) -> GulfInvoice:
        """Transition invoice to a new status. Validates allowed transitions."""
        inv = self._get(invoice_id)
        allowed = _VALID_TRANSITIONS.get(inv.status, set())
        if new_status not in allowed:
            raise ValueError(
                f"Cannot transition invoice {inv.invoice_number} "
                f"from {inv.status.value} → {new_status.value}. "
                f"Allowed: {[s.value for s in allowed]}"
            )
        old_status = inv.status
        inv.status = new_status
        inv.updated_at = datetime.now(tz=timezone.utc)
        self._log_event(
            inv, "status_change",
            f"{old_status.value} → {new_status.value}",
            actor=actor, note=note,
        )
        logger.info(
            "[InvoiceLifecycle] %s: %s → %s by %s",
            inv.invoice_number, old_status.value, new_status.value, actor,
        )
        return inv

    def issue(self, invoice_id: str, actor: str = "system") -> GulfInvoice:
        return self.transition(invoice_id, InvoiceStatus.ISSUED, actor, "Invoice issued")

    def mark_sent(self, invoice_id: str, actor: str = "system") -> GulfInvoice:
        return self.transition(invoice_id, InvoiceStatus.SENT, actor, "Invoice sent to customer")

    def cancel(self, invoice_id: str, reason: str, actor: str = "system") -> GulfInvoice:
        return self.transition(invoice_id, InvoiceStatus.CANCELLED, actor, f"Cancelled: {reason}")

    #  Payments 

    def record_payment(
        self,
        invoice_id: str,
        amount: Decimal,
        method: str,
        reference: Optional[str] = None,
        actor: str = "system",
    ) -> tuple[GulfInvoice, InvoicePayment]:
        """Record a payment against an invoice."""
        inv = self._get(invoice_id)
        if inv.status in (InvoiceStatus.CANCELLED, InvoiceStatus.VOID):
            raise ValueError(f"Cannot record payment on {inv.status.value} invoice")

        payment = InvoicePayment(
            payment_id=str(uuid.uuid4()),
            amount=amount,
            currency=inv.currency,
            method=method,
            paid_at=datetime.now(tz=timezone.utc),
            reference=reference,
        )
        inv.payments.append(payment)
        inv.updated_at = datetime.now(tz=timezone.utc)

        # Auto-transition status
        if inv.balance_due <= 0:
            inv.status = InvoiceStatus.PAID
            self._log_event(inv, "paid", f"Fully paid. Total: {inv.total_amount} {inv.currency}")
        elif inv.amount_paid > 0:
            inv.status = InvoiceStatus.PARTIALLY_PAID
            self._log_event(inv, "partial_payment", f"Paid {amount}, remaining {inv.balance_due}")

        logger.info(
            "[InvoiceLifecycle] Payment %.2f %s recorded on %s — balance: %.2f",
            float(amount), inv.currency, inv.invoice_number, float(inv.balance_due),
        )
        return inv, payment

    def check_overdue(self, invoice_id: str) -> GulfInvoice:
        """Mark invoice as overdue if past due date."""
        inv = self._get(invoice_id)
        if inv.is_overdue and inv.status == InvoiceStatus.SENT:
            return self.transition(invoice_id, InvoiceStatus.OVERDUE, "system", "Auto-marked overdue")
        return inv

    #  Queries 

    def get(self, invoice_id: str) -> Optional[GulfInvoice]:
        return self._invoices.get(invoice_id)

    def list_by_status(self, status: InvoiceStatus) -> list[GulfInvoice]:
        return [inv for inv in self._invoices.values() if inv.status == status]

    def list_overdue(self) -> list[GulfInvoice]:
        return [inv for inv in self._invoices.values() if inv.is_overdue]

    #  Internal helpers 

    def _get(self, invoice_id: str) -> GulfInvoice:
        inv = self._invoices.get(invoice_id)
        if not inv:
            raise KeyError(f"Invoice {invoice_id} not found")
        return inv

    def _log_event(
        self, inv: GulfInvoice, event_type: str,
        description: str, actor: str = "system", note: str = "",
    ) -> None:
        inv.history.append({
            "event_type":  event_type,
            "description": description,
            "actor":       actor,
            "note":        note,
            "timestamp":   datetime.now(tz=timezone.utc).isoformat(),
        })
