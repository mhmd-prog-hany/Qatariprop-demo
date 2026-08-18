"""
domain/models/payment.py
~~~~~~~~~~~~~~~~~~~~~~~~~
Payment and invoice domain entities.
نماذج المدفوعات والفواتير.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from domain.models.enums import PaymentMethod, PaymentStatus, PaymentType
from domain.value_objects.money import Money


@dataclass
class Payment:
    """
    Payment domain entity.

    Represents a single financial transaction in the system.
    Covers rent, deposits, late fees, maintenance charges, etc.

    نموذج الدفعة المالية. يمثل معاملة مالية واحدة في النظام.
    يغطي الإيجار والودائع وغرامات التأخير ورسوم الصيانة.

    Attributes:
        id: Auto-assigned database ID.
        reference_number: Human-readable reference (e.g. "PAY-2024-0001").
        contract_id: FK to Contract.
        tenant_id: FK to Tenant.
        property_id: FK to Property.
        payment_type: Rent, Deposit, Late Fee, etc.
        status: Pending, Partial, Paid, Overdue, etc.
        amount_due: Total amount owed.
        amount_paid: Total amount actually paid so far.
        currency: Payment currency code.
        due_date: When payment is due.
        payment_date: When payment was made (null if unpaid).
        payment_method: Cash, Bank Transfer, Cheque, etc.
        transaction_reference: Bank/payment gateway reference.
        period_start / period_end: Billing period this covers.
        late_fee_amount: Late fee added if applicable.
        notes: Internal notes.
        receipt_path: Path to uploaded receipt.
        created_at / updated_at: Timestamps.
    """

    id: int | None
    reference_number: str
    contract_id: int
    tenant_id: int
    property_id: int
    payment_type: PaymentType
    amount_due: Money
    due_date: date

    status: PaymentStatus = PaymentStatus.PENDING
    amount_paid: Money = field(default_factory=lambda: Money.zero("QAR"))
    payment_date: date | None = None
    payment_method: PaymentMethod | None = None
    transaction_reference: str = ""

    period_start: date | None = None
    period_end: date | None = None

    late_fee_amount: Money = field(default_factory=lambda: Money.zero("QAR"))
    late_fee_applied_at: datetime | None = None

    notes: str = ""
    receipt_path: str = ""

    created_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))

    def __post_init__(self) -> None:
        # Sync currency of amount_paid with amount_due
        if self.amount_paid.is_zero():
            self.amount_paid = Money.zero(self.amount_due.currency)
        if self.late_fee_amount.is_zero():
            self.late_fee_amount = Money.zero(self.amount_due.currency)

    # ------------------------------------------------------------------
    # Computed properties
    # ------------------------------------------------------------------

    @property
    def amount_outstanding(self) -> Money:
        """Amount still owed (including late fee)."""
        total_due = self.amount_due + self.late_fee_amount
        return total_due - self.amount_paid

    @property
    def total_due(self) -> Money:
        """Total due including any late fees."""
        return self.amount_due + self.late_fee_amount

    @property
    def is_overdue(self) -> bool:
        """True if past due date and not fully paid."""
        return (
            self.status not in (PaymentStatus.PAID, PaymentStatus.WAIVED, PaymentStatus.CANCELLED)
            and date.today() > self.due_date
        )

    @property
    def days_overdue(self) -> int:
        """Number of days past due date (0 if not overdue)."""
        if not self.is_overdue:
            return 0
        return (date.today() - self.due_date).days

    @property
    def is_fully_paid(self) -> bool:
        """True if amount paid covers total due."""
        return self.amount_paid >= self.total_due

    @property
    def payment_percentage(self) -> Decimal:
        """Percentage of payment that has been made."""
        if self.total_due.is_zero():
            return Decimal("100")
        return (self.amount_paid.amount / self.total_due.amount) * Decimal("100")

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def record_payment(
        self,
        amount: Money,
        method: PaymentMethod,
        payment_date: date | None = None,
        reference: str = "",
        notes: str = "",
    ) -> None:
        """
        Record a payment (full or partial).

        Args:
            amount: Amount being paid.
            method: Payment method used.
            payment_date: Date of payment (defaults to today).
            reference: Transaction reference number.
            notes: Additional notes.
        """
        self.amount_paid = self.amount_paid + amount
        self.payment_method = method
        self.payment_date = payment_date or date.today()
        if reference:
            self.transaction_reference = reference
        if notes:
            self.notes = f"{self.notes}\n{notes}".strip()

        if self.is_fully_paid:
            self.status = PaymentStatus.PAID
        elif self.amount_paid.is_positive():
            self.status = PaymentStatus.PARTIAL

        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def apply_late_fee(self, percentage: Decimal) -> Money:
        """
        Apply a late fee to this payment.

        Args:
            percentage: Late fee percentage (e.g. 5.0 for 5%).

        Returns:
            The late fee amount applied.
        """
        fee = self.amount_due.percentage(percentage)
        self.late_fee_amount = self.late_fee_amount + fee
        self.late_fee_applied_at = datetime.now(UTC).replace(tzinfo=None)
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)
        if self.status == PaymentStatus.PENDING:
            self.status = PaymentStatus.OVERDUE
        return fee

    def waive(self, notes: str = "") -> None:
        """Waive the payment."""
        self.status = PaymentStatus.WAIVED
        if notes:
            self.notes = f"{self.notes}\n[WAIVED] {notes}".strip()
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def cancel(self, notes: str = "") -> None:
        """Cancel the payment."""
        self.status = PaymentStatus.CANCELLED
        if notes:
            self.notes = f"{self.notes}\n[CANCELLED] {notes}".strip()
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def __repr__(self) -> str:
        return (
            f"Payment(id={self.id}, ref={self.reference_number!r}, "
            f"type={self.payment_type.value}, status={self.status.value}, "
            f"due={self.amount_due})"
        )
