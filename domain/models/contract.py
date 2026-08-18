"""
domain/models/contract.py
~~~~~~~~~~~~~~~~~~~~~~~~~~
Rental contract (lease) domain entity with full lifecycle support.
نموذج عقد الإيجار مع دعم كامل لدورة الحياة.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from decimal import Decimal

from domain.exceptions import (
    ContractAlreadyActiveError,
    ContractNotActiveError,
    InvalidLeaseTermError,
)
from domain.models.enums import (
    ContractStatus,
    PaymentFrequency,
    TerminationReason,
)
from domain.value_objects.money import Money


@dataclass
class ContractClause:
    """A custom clause in the rental contract."""
    title: str
    body: str
    title_ar: str = ""
    body_ar: str = ""
    is_mandatory: bool = False
    order: int = 0


@dataclass
class Contract:
    """
    Rental contract domain entity.

    Represents the legal agreement between a property owner and tenant.
    Manages the full lease lifecycle: draft → active → expired/terminated/renewed.

    نموذج عقد الإيجار. يمثل الاتفاقية القانونية بين المالك والمستأجر.
    يدير دورة الحياة الكاملة: مسودة → نشط → منتهي/مُنهى/مجدد.

    Attributes:
        id: Auto-assigned database ID.
        contract_number: Human-readable contract number.
        property_id: FK to Property.
        tenant_id: FK to Tenant.
        owner_id: FK to User (owner).
        status: Current contract status.
        start_date: Lease commencement date.
        end_date: Lease expiry date.
        monthly_rent: Agreed monthly rent amount.
        security_deposit: Deposit amount.
        payment_frequency: How often rent is paid.
        grace_period_days: Days after due before late fee applies.
        late_fee_percentage: Percentage charged on overdue rent.
        auto_renew: Whether to auto-renew on expiry.
        renewal_notice_days: Days notice required before expiry.
        parent_contract_id: FK to original contract (for renewals).
        signed_at: When contract was signed.
        terminated_at: When contract was terminated.
        termination_reason: Reason for termination.
        termination_notes: Notes on termination.
        clauses: Custom contract clauses.
        notes: Internal notes.
        created_at / updated_at: Timestamps.
    """

    id: int | None
    contract_number: str
    property_id: int
    tenant_id: int
    owner_id: int
    start_date: date
    end_date: date
    monthly_rent: Money
    security_deposit: Money

    status: ContractStatus = ContractStatus.DRAFT
    payment_frequency: PaymentFrequency = PaymentFrequency.MONTHLY
    grace_period_days: int = 5
    late_fee_percentage: Decimal = Decimal("5.0")
    payment_day: int = 1
    special_conditions: str = ""
    auto_renew: bool = False
    renewal_notice_days: int = 30
    parent_contract_id: int | None = None

    # Signing info
    signed_at: datetime | None = None
    signed_by_tenant: bool = False
    signed_by_owner: bool = False

    # Termination info
    terminated_at: datetime | None = None
    termination_reason: TerminationReason | None = None
    termination_notes: str = ""
    termination_effective_date: date | None = None

    # Renewal info
    renewed_to_contract_id: int | None = None

    # Content
    clauses: list[ContractClause] = field(default_factory=list)
    notes: str = ""
    document_path: str = ""

    created_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))

    def __post_init__(self) -> None:
        if self.end_date <= self.start_date:
            raise InvalidLeaseTermError("End date must be after start date")
        if self.monthly_rent.amount <= Decimal("0"):
            raise InvalidLeaseTermError("Monthly rent must be positive")
        if self.security_deposit.amount < Decimal("0"):
            raise InvalidLeaseTermError("Security deposit cannot be negative")

    # ------------------------------------------------------------------
    # Computed properties
    # ------------------------------------------------------------------

    @property
    def duration_days(self) -> int:
        """Total duration of the contract in days."""
        return (self.end_date - self.start_date).days

    @property
    def duration_months(self) -> float:
        """Approximate duration in months."""
        return self.duration_days / 30.44

    @property
    def is_active(self) -> bool:
        return self.status == ContractStatus.ACTIVE

    @property
    def is_expired(self) -> bool:
        return self.status == ContractStatus.EXPIRED

    @property
    def is_terminated(self) -> bool:
        return self.status == ContractStatus.TERMINATED

    @property
    def days_remaining(self) -> int:
        """Days until contract expiry (negative if past)."""
        return (self.end_date - date.today()).days

    def is_expiring_soon(self, threshold_days: int = 30) -> bool:
        """True if contract expires within threshold_days."""
        return 0 < self.days_remaining <= threshold_days

    @property
    def total_rent_value(self) -> Money:
        """Total rent over the full contract duration."""
        months = Decimal(str(round(self.duration_months)))
        return self.monthly_rent * months

    @property
    def total_contract_value(self) -> Money:
        """Total contract value including deposit."""
        return self.total_rent_value + self.security_deposit

    @property
    def is_fully_signed(self) -> bool:
        """True if both parties have signed."""
        return self.signed_by_tenant and self.signed_by_owner

    def next_payment_due_date(self, from_date: date | None = None) -> date:
        """
        Calculate the next rent due date.

        Args:
            from_date: Reference date (defaults to today).

        Returns:
            Next due date based on payment frequency.
        """
        today = from_date or date.today()
        interval_months = self.payment_frequency.months_interval

        # Find the payment date in the current cycle
        current = self.start_date
        while current <= today:
            # Advance by interval
            month = current.month + interval_months
            year = current.year + (month - 1) // 12
            month = ((month - 1) % 12) + 1
            try:
                current = current.replace(year=year, month=month)
            except ValueError:
                # Handle month-end edge cases
                import calendar
                last_day = calendar.monthrange(year, month)[1]
                current = current.replace(year=year, month=month, day=last_day)

        return current

    # ------------------------------------------------------------------
    # Lifecycle transitions
    # ------------------------------------------------------------------

    def submit_for_signature(self) -> None:
        """Move contract from Draft to Pending Signature."""
        if self.status != ContractStatus.DRAFT:
            raise ContractAlreadyActiveError(self.id or 0)
        self.status = ContractStatus.PENDING_SIGNATURE
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def sign_by_tenant(self) -> None:
        """Record tenant's signature."""
        self.signed_by_tenant = True
        self._check_and_activate()
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def sign_by_owner(self) -> None:
        """Record owner's signature."""
        self.signed_by_owner = True
        self._check_and_activate()
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def _check_and_activate(self) -> None:
        """Activate contract if both parties signed."""
        if self.signed_by_tenant and self.signed_by_owner and self.status == ContractStatus.PENDING_SIGNATURE:
            self.status = ContractStatus.ACTIVE
            self.signed_at = datetime.now(UTC).replace(tzinfo=None)

    def activate(self) -> None:
        """Directly activate contract (admin action)."""
        if self.status == ContractStatus.ACTIVE:
            raise ContractAlreadyActiveError(self.id or 0)
        self.status = ContractStatus.ACTIVE
        self.signed_at = datetime.now(UTC).replace(tzinfo=None)
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def expire(self) -> None:
        """Mark contract as expired."""
        self.status = ContractStatus.EXPIRED
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def terminate(
        self,
        reason: TerminationReason,
        notes: str = "",
        effective_date: date | None = None,
    ) -> None:
        """
        Terminate the contract.

        Args:
            reason: Reason for termination.
            notes: Additional notes.
            effective_date: When termination takes effect (defaults to today).
        """
        if self.status not in (ContractStatus.ACTIVE, ContractStatus.SUSPENDED):
            raise ContractNotActiveError(self.id or 0)
        self.status = ContractStatus.TERMINATED
        self.termination_reason = reason
        self.termination_notes = notes
        self.terminated_at = datetime.now(UTC).replace(tzinfo=None)
        self.termination_effective_date = effective_date or date.today()
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def renew(self, new_contract_id: int) -> None:
        """Mark this contract as renewed (replaced by new_contract_id)."""
        self.status = ContractStatus.RENEWED
        self.renewed_to_contract_id = new_contract_id
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def add_clause(self, title: str, body: str,
                   title_ar: str = "", body_ar: str = "") -> None:
        """Add a custom clause to the contract."""
        order = len(self.clauses) + 1
        self.clauses.append(
            ContractClause(title=title, body=body,
                           title_ar=title_ar, body_ar=body_ar, order=order)
        )
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def __repr__(self) -> str:
        return (
            f"Contract(id={self.id}, number={self.contract_number!r}, "
            f"property_id={self.property_id}, tenant_id={self.tenant_id}, "
            f"status={self.status.value})"
        )
