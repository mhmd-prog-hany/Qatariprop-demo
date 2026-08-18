"""
application/use_cases/use_cases.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Single-responsibility use case classes for QatariProp.
حالات الاستخدام المتخصصة.
"""

from __future__ import annotations

import contextlib
import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from infrastructure.notifications import NotificationService

from application.interfaces import (
    IContractRepository,
    IPaymentRepository,
    IPropertyRepository,
    ITenantRepository,
)
from domain.models.enums import PaymentType, PropertyStatus
from domain.models.payment import Payment
from domain.models.user import User
from domain.value_objects.money import Money

logger = logging.getLogger(__name__)


@dataclass
class UseCaseResult:
    """Result object returned from use cases."""
    success: bool
    message: str
    message_ar: str = ""
    data: object | None = None
    error_code: str | None = None

    @classmethod
    def ok(cls, data: object = None, message: str = "Success",
           message_ar: str = "نجاح") -> UseCaseResult:
        return cls(success=True, message=message, message_ar=message_ar, data=data)

    @classmethod
    def fail(cls, message: str, error_code: str = "ERROR",
             message_ar: str = "") -> UseCaseResult:
        return cls(success=False, message=message, error_code=error_code, message_ar=message_ar)


class GenerateMonthlyRentInvoices:
    """Generate monthly rent invoices for all active contracts."""

    def __init__(self, contract_repo: IContractRepository,
                 payment_repo: IPaymentRepository) -> None:
        self._contracts = contract_repo
        self._payments = payment_repo

    def execute(self, current_user: User,
                target_month: date | None = None) -> UseCaseResult:
        if not current_user.is_admin:
            return UseCaseResult.fail("Only admins can generate invoices",
                                      "FORBIDDEN", "المدراء فقط يمكنهم توليد الفواتير")
        import calendar
        today = target_month or date.today().replace(day=1)
        last_day = calendar.monthrange(today.year, today.month)[1]
        month_end = today.replace(day=last_day)
        contracts, _ = self._contracts.get_all(status="active", page=1, page_size=1000)
        created = 0
        skipped = 0
        for contract in contracts:
            existing = self._payments.get_pending_for_contract(contract.id)
            if any(p.period_start and p.period_start.month == today.month
                   and p.period_start.year == today.year for p in existing):
                skipped += 1
                continue
            if contract.end_date < today or contract.start_date > month_end:
                skipped += 1
                continue
            ref = self._payments.get_next_reference_number()
            invoice = Payment(
                id=None, reference_number=ref,
                contract_id=contract.id, tenant_id=contract.tenant_id,
                property_id=contract.property_id,
                payment_type=PaymentType.RENT,
                amount_due=contract.monthly_rent,
                amount_paid=Money.zero(contract.monthly_rent.currency),
                due_date=today, period_start=today, period_end=month_end,
            )
            self._payments.save(invoice)
            created += 1
        logger.info("Invoices: %d created, %d skipped for %s", created, skipped,
                    today.strftime("%B %Y"))
        return UseCaseResult.ok(
            data={"created": created, "skipped": skipped},
            message=f"Generated {created} invoices, {skipped} skipped",
            message_ar=f"تم إنشاء {created} فاتورة، تجاوز {skipped}",
        )


class ProcessExpiredContracts:
    """Mark contracts as expired when their end_date has passed."""

    def __init__(self, contract_repo: IContractRepository,
                 property_repo: IPropertyRepository) -> None:
        self._contracts = contract_repo
        self._properties = property_repo

    def execute(self, current_user: User) -> UseCaseResult:
        if not current_user.is_admin:
            return UseCaseResult.fail("Only admins can run this process", "FORBIDDEN")
        today = date.today()
        active_contracts, _ = self._contracts.get_all(
            status="active", page=1, page_size=5000
        )
        expired_count = 0
        for contract in active_contracts:
            if contract.end_date < today:
                contract.expire()
                self._contracts.save(contract)
                prop = self._properties.get_by_id(contract.property_id)
                if prop and prop.status == PropertyStatus.OCCUPIED:
                    prop.mark_available()
                    self._properties.save(prop)
                expired_count += 1
        return UseCaseResult.ok(
            data={"expired": expired_count},
            message=f"Processed {expired_count} expired contracts",
            message_ar=f"تمت معالجة {expired_count} عقد منتهٍ",
        )


class ApplyOverdueLateFeesUseCase:
    """Apply late fee charges to all overdue payments."""

    def __init__(self, payment_repo: IPaymentRepository,
                 contract_repo: IContractRepository,
                 tenant_repo: ITenantRepository,
                 notification_service: NotificationService) -> None:
        self._payments = payment_repo
        self._contracts = contract_repo
        self._tenants = tenant_repo
        self._notifications = notification_service

    def execute(self, current_user: User,
                as_of_date: date | None = None) -> UseCaseResult:
        if not current_user.is_admin:
            return UseCaseResult.fail("Only admins can apply late fees", "FORBIDDEN")
        today = as_of_date or date.today()
        overdue_payments = self._payments.get_overdue()
        applied = 0
        total_fees = Decimal("0")
        currency = "QAR"
        for payment in overdue_payments:
            if payment.late_fee_applied_at:
                continue
            contract = self._contracts.get_by_id(payment.contract_id)
            if not contract:
                continue
            if (today - payment.due_date).days <= contract.grace_period_days:
                continue
            fee = payment.apply_late_fee(contract.late_fee_percentage)
            self._payments.save(payment)
            currency = fee.currency
            total_fees += fee.amount
            applied += 1
            tenant = self._tenants.get_by_id(payment.tenant_id)
            if tenant:
                with contextlib.suppress(Exception):
                    self._notifications.notify_rent_overdue(
                        tenant_name=tenant.display_name(),
                        tenant_phone=tenant.contact.whatsapp_number,
                        amount=str(payment.amount_due),
                        days_overdue=payment.days_overdue,
                        property_name=f"Property #{payment.property_id}",
                    )
        return UseCaseResult.ok(
            data={"fees_applied": applied,
                  "total_fees": str(Money.of(total_fees, currency))},
            message=f"Applied late fees to {applied} payments. Total: {currency} {total_fees:,.2f}",
        )


class ValidateTenantKYC:
    """Validate tenant KYC documents and status."""

    def __init__(self, tenant_repo: ITenantRepository) -> None:
        self._tenants = tenant_repo

    def execute(self, tenant_id: int, current_user: User) -> UseCaseResult:
        if not (current_user.is_admin or current_user.is_owner):
            return UseCaseResult.fail("Permission denied", "FORBIDDEN")
        tenant = self._tenants.get_by_id(tenant_id)
        if not tenant:
            return UseCaseResult.fail(f"Tenant {tenant_id} not found", "NOT_FOUND")
        issues = []
        warnings = []
        if tenant.is_blacklisted:
            issues.append(f"Blacklisted: {tenant.blacklist_reason}")
        if tenant.id_is_expired:
            issues.append(f"ID expired: {tenant.id_expiry_date}")
        elif tenant.id_expires_soon:
            warnings.append(f"ID expires soon: {tenant.id_expiry_date}")
        if not tenant.national_id:
            issues.append("Missing national ID")
        if not tenant.contact.phone:
            issues.append("Missing phone")
        is_valid = len(issues) == 0
        return UseCaseResult(
            success=is_valid,
            message="KYC valid" if is_valid else f"Issues: {'; '.join(issues)}",
            message_ar="الهوية سارية" if is_valid else f"مشاكل: {'; '.join(issues)}",
            data={"tenant_id": tenant_id, "name": tenant.full_name,
                  "is_valid": is_valid, "issues": issues, "warnings": warnings},
        )
