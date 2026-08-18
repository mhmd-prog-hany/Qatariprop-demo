"""
application/services/payment_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Payment collection and financial tracking service.
خدمة تحصيل المدفوعات والتتبع المالي.
"""

from __future__ import annotations

import logging
from datetime import date
from decimal import Decimal

from application.dto import PaymentCreateDTO, PaymentRecordDTO, PaymentResponseDTO
from application.interfaces import IContractRepository, IPaymentRepository
from domain.exceptions import (
    AuthorizationError,
    ContractNotFoundError,
    PaymentNotFoundError,
)
from domain.models.enums import PaymentStatus, PaymentType
from domain.models.payment import Payment
from domain.models.user import User
from domain.value_objects.money import Money

logger = logging.getLogger(__name__)


class PaymentService:
    """
    Payment management service.

    Handles rent collection, late fee application, overdue tracking,
    and financial summaries.

    خدمة إدارة المدفوعات. تتعامل مع تحصيل الإيجار وتطبيق غرامات
    التأخير وتتبع المتأخرات والملخصات المالية.
    """

    def __init__(
        self,
        payment_repository: IPaymentRepository,
        contract_repository: IContractRepository,
    ) -> None:
        self._payments = payment_repository
        self._contracts = contract_repository

    # ------------------------------------------------------------------
    # Create payment records
    # ------------------------------------------------------------------

    def create_payment(self, dto: PaymentCreateDTO, current_user: User) -> Payment:
        """
        Create a new payment record (invoice/bill).

        Args:
            dto: Payment creation data.
            current_user: Must be admin or owner.

        Returns:
            Newly created Payment entity.
        """
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Only admins and owners can create payment records")

        reference = self._payments.get_next_reference_number()
        amount = Money.of(dto.amount, dto.currency)

        payment = Payment(
            id=None,
            reference_number=reference,
            contract_id=dto.contract_id,
            tenant_id=dto.tenant_id,
            property_id=dto.property_id,
            payment_type=dto.payment_type,
            amount_due=amount,
            amount_paid=Money.zero(dto.currency),
            due_date=dto.due_date,
            period_start=dto.period_start,
            period_end=dto.period_end,
            notes=dto.notes,
        )

        saved = self._payments.save(payment)
        logger.info("Payment record created: %s (amount=%s, due=%s)",
                    saved.reference_number, amount, dto.due_date)
        return saved

    def generate_rent_invoices(
        self, contract_id: int, current_user: User
    ) -> list[Payment]:
        """
        Generate all rent payment records for a contract.

        Creates one payment record per payment period for the
        full duration of the contract.

        Args:
            contract_id: Contract to generate invoices for.
            current_user: Must be admin or owner.

        Returns:
            List of created Payment records.
        """
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Permission denied")

        contract = self._contracts.get_by_id(contract_id)
        if not contract:
            raise ContractNotFoundError(contract_id)

        # Check if rent invoices already exist (not deposits or other types)
        existing = self._payments.get_pending_for_contract(contract_id)
        rent_existing = [p for p in existing if p.payment_type == PaymentType.RENT]
        if rent_existing:
            from domain.exceptions import BusinessRuleViolationError
            raise BusinessRuleViolationError(
                f"Rent invoices already exist for contract {contract.contract_number}"
            )

        payments: list[Payment] = []
        interval_months = contract.payment_frequency.months_interval

        current_start = contract.start_date
        while current_start < contract.end_date:
            # Calculate period end
            month = current_start.month + interval_months
            year = current_start.year + (month - 1) // 12
            month = ((month - 1) % 12) + 1
            try:
                period_end = current_start.replace(year=year, month=month)
            except ValueError:
                import calendar
                last_day = calendar.monthrange(year, month)[1]
                period_end = current_start.replace(year=year, month=month, day=last_day)

            if period_end > contract.end_date:
                period_end = contract.end_date

            # For non-monthly, calculate prorated amount
            if interval_months == 1:
                amount = contract.monthly_rent
            else:
                amount = contract.monthly_rent * interval_months

            reference = self._payments.get_next_reference_number()
            payment = Payment(
                id=None,
                reference_number=reference,
                contract_id=contract_id,
                tenant_id=contract.tenant_id,
                property_id=contract.property_id,
                payment_type=PaymentType.RENT,
                amount_due=amount,
                amount_paid=Money.zero(amount.currency),
                due_date=current_start,
                period_start=current_start,
                period_end=period_end,
            )
            saved = self._payments.save(payment)
            payments.append(saved)
            current_start = period_end

        logger.info("Generated %d rent invoices for contract %s",
                    len(payments), contract.contract_number)
        return payments

    # ------------------------------------------------------------------
    # Record payment
    # ------------------------------------------------------------------

    def record_payment(
        self, payment_id: int, dto: PaymentRecordDTO, current_user: User
    ) -> Payment:
        """
        Record an actual payment against an invoice.

        Supports partial payments. Automatically applies 'PAID' status
        when amount_paid >= amount_due.

        Args:
            payment_id: Payment record to update.
            dto: Payment recording data.
            current_user: Must be admin or owner.

        Returns:
            Updated Payment entity.
        """
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Permission denied")

        payment = self._payments.get_by_id(payment_id)
        if not payment:
            raise PaymentNotFoundError(payment_id)

        if payment.status in (PaymentStatus.PAID, PaymentStatus.WAIVED,
                              PaymentStatus.CANCELLED):
            from domain.exceptions import BusinessRuleViolationError
            raise BusinessRuleViolationError(
                f"Payment {payment.reference_number} is already {payment.status.value}"
            )

        amount = Money.of(dto.amount, payment.amount_due.currency)
        payment.record_payment(
            amount=amount,
            method=dto.payment_method,
            payment_date=dto.payment_date or date.today(),
            reference=dto.transaction_reference,
            notes=dto.notes,
        )

        saved = self._payments.save(payment)
        logger.info("Payment recorded: %s — %s paid (status=%s)",
                    saved.reference_number, amount, saved.status.value)
        return saved

    # ------------------------------------------------------------------
    # Late fees
    # ------------------------------------------------------------------

    def apply_late_fees(
        self, current_user: User, as_of_date: date | None = None
    ) -> list[tuple[Payment, Money]]:
        """
        Apply late fees to all overdue payments.

        Checks the grace period before applying fees.

        Args:
            current_user: Must be admin.
            as_of_date: Reference date (defaults to today).

        Returns:
            List of (Payment, fee_applied) tuples.
        """
        # POLICY: apply_late_fees is an admin-only BATCH operation that modifies
        # many payments at once. record_payment (owner-allowed) is a single-payment
        # operation by the owner confirming their own payment. These are intentionally
        # different permissions — not a conflict.
        if not current_user.is_admin:
            raise AuthorizationError("Only admins can apply late fees")

        today = as_of_date or date.today()
        overdue_payments = self._payments.get_overdue()
        applied: list[tuple[Payment, Money]] = []

        for payment in overdue_payments:
            # Get contract for grace period settings
            contract = self._contracts.get_by_id(payment.contract_id)
            if not contract:
                continue

            days_late = (today - payment.due_date).days
            if days_late <= contract.grace_period_days:
                continue  # Still within grace period

            if payment.late_fee_applied_at is not None:
                continue  # Already applied

            fee = payment.apply_late_fee(contract.late_fee_percentage)
            self._payments.save(payment)
            applied.append((payment, fee))
            logger.info("Late fee applied to %s: %s", payment.reference_number, fee)

        return applied

    def waive_payment(
        self, payment_id: int, notes: str, current_user: User
    ) -> Payment:
        """Waive a payment (admin only)."""
        if not current_user.is_admin:
            raise AuthorizationError("Only admins can waive payments")

        payment = self._payments.get_by_id(payment_id)
        if not payment:
            raise PaymentNotFoundError(payment_id)

        payment.waive(notes)
        return self._payments.save(payment)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def get_payment(self, payment_id: int, current_user: User) -> Payment:
        """Get payment by ID."""
        payment = self._payments.get_by_id(payment_id)
        if not payment:
            raise PaymentNotFoundError(payment_id)
        if current_user.is_tenant and payment.tenant_id != current_user.id:
            raise AuthorizationError("Access denied")
        return payment

    def list_payments(
        self,
        current_user: User,
        contract_id: int | None = None,
        tenant_id: int | None = None,
        property_id: int | None = None,
        status: str | None = None,
        payment_type: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Payment], int]:
        """List payments with filters."""
        if current_user.is_tenant:
            tenant_id = current_user.id

        return self._payments.get_all(
            contract_id=contract_id,
            tenant_id=tenant_id,
            property_id=property_id,
            status=status,
            payment_type=payment_type,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )

    def get_overdue_payments(
        self, current_user: User
    ) -> list[Payment]:
        """Get all overdue payments."""
        owner_id = current_user.id if current_user.is_owner else None
        return self._payments.get_overdue(owner_id=owner_id)

    def get_tenant_statement(
        self,
        tenant_id: int,
        date_from: date | None = None,
        date_to: date | None = None,
    ) -> dict[str, object]:
        """
        Generate a financial statement for a tenant.

        Returns:
            Dict with payment history and totals.
        """
        payments, total_count = self._payments.get_all(
            tenant_id=tenant_id,
            date_from=date_from,
            date_to=date_to,
            page=1,
            page_size=1000,
        )

        total_due = Decimal("0")
        total_paid = Decimal("0")
        total_late_fees = Decimal("0")
        currency = "QAR"

        for p in payments:
            currency = p.amount_due.currency
            total_due += p.total_due.amount
            total_paid += p.amount_paid.amount
            total_late_fees += p.late_fee_amount.amount

        return {
            "tenant_id": tenant_id,
            "total_records": total_count,
            "payments": payments,
            "total_due": Money.of(total_due, currency),
            "total_paid": Money.of(total_paid, currency),
            "total_outstanding": Money.of(total_due - total_paid, currency),
            "total_late_fees": Money.of(total_late_fees, currency),
            "currency": currency,
        }

    def to_response_dto(self, payment: Payment) -> PaymentResponseDTO:
        """Convert Payment entity to response DTO."""
        return PaymentResponseDTO(
            id=payment.id,  # type: ignore[arg-type]
            reference_number=payment.reference_number,
            contract_id=payment.contract_id,
            tenant_id=payment.tenant_id,
            property_id=payment.property_id,
            payment_type=payment.payment_type,
            status=payment.status,
            amount_due_amount=payment.amount_due.amount,
            amount_due_currency=payment.amount_due.currency,
            amount_paid_amount=payment.amount_paid.amount,
            amount_outstanding_amount=payment.amount_outstanding.amount,
            late_fee_amount=payment.late_fee_amount.amount,
            due_date=payment.due_date,
            payment_date=payment.payment_date,
            days_overdue=payment.days_overdue,
            created_at=payment.created_at,
        )
