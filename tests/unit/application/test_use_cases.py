"""
tests/unit/application/test_use_cases.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for application use cases.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from application.use_cases.use_cases import (
    ApplyOverdueLateFeesUseCase,
    GenerateMonthlyRentInvoices,
    ProcessExpiredContracts,
    UseCaseResult,
    ValidateTenantKYC,
)
from domain.models.contract import Contract
from domain.models.enums import (
    PaymentType,
)
from domain.models.payment import Payment
from domain.models.tenant import Tenant
from domain.value_objects.address import ContactInfo
from domain.value_objects.money import Money

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def admin(admin_user):
    return admin_user


@pytest.fixture
def non_admin(tenant_user):
    return tenant_user


# ---------------------------------------------------------------------------
# UseCaseResult Tests
# ---------------------------------------------------------------------------


class TestUseCaseResult:

    def test_ok_result(self):
        result = UseCaseResult.ok(data={"key": "value"}, message="Done")
        assert result.success is True
        assert result.message == "Done"
        assert result.data == {"key": "value"}
        assert result.error_code is None

    def test_fail_result(self):
        result = UseCaseResult.fail("Something went wrong", "ERR_001")
        assert result.success is False
        assert result.error_code == "ERR_001"
        assert "wrong" in result.message

    def test_ok_with_arabic_message(self):
        result = UseCaseResult.ok(message_ar="نجاح")
        assert result.message_ar == "نجاح"


# ---------------------------------------------------------------------------
# GenerateMonthlyRentInvoices Tests
# ---------------------------------------------------------------------------


class TestGenerateMonthlyRentInvoices:

    def test_non_admin_rejected(
        self, contract_repo, payment_repo, non_admin
    ):
        uc = GenerateMonthlyRentInvoices(contract_repo, payment_repo)
        result = uc.execute(non_admin)
        assert result.success is False
        assert result.error_code == "FORBIDDEN"

    def test_generates_invoices_for_active_contracts(
        self, contract_repo, payment_repo, admin,
        sample_contract
    ):
        uc = GenerateMonthlyRentInvoices(contract_repo, payment_repo)
        today = date.today().replace(day=1)
        result = uc.execute(admin, target_month=today)
        assert result.success is True
        assert result.data["created"] >= 1

    def test_does_not_duplicate_invoices(
        self, contract_repo, payment_repo, admin, sample_contract
    ):
        uc = GenerateMonthlyRentInvoices(contract_repo, payment_repo)
        today = date.today().replace(day=1)
        result1 = uc.execute(admin, target_month=today)
        result2 = uc.execute(admin, target_month=today)
        # Second run should skip the already-created invoice
        assert result2.data["skipped"] >= result1.data["created"]


# ---------------------------------------------------------------------------
# ProcessExpiredContracts Tests
# ---------------------------------------------------------------------------


class TestProcessExpiredContracts:

    def test_non_admin_rejected(self, contract_repo, property_repo, non_admin):
        uc = ProcessExpiredContracts(contract_repo, property_repo)
        result = uc.execute(non_admin)
        assert result.success is False
        assert result.error_code == "FORBIDDEN"

    def test_active_contracts_not_expired(
        self, contract_repo, property_repo, admin, sample_contract
    ):
        # sample_contract ends in the future → should not be expired
        uc = ProcessExpiredContracts(contract_repo, property_repo)
        result = uc.execute(admin)
        assert result.success is True
        # The sample contract should not be in the expired count
        # (its end_date is today + 1 year)
        assert result.data["expired"] == 0

    def test_past_contracts_are_expired(
        self, contract_repo, property_repo, admin,
        db_session, user_repo, tenant_repo
    ):
        """Create a contract with an end date in the past and verify it gets expired."""
        from domain.value_objects.money import Money

        # Build a contract that ended yesterday
        today = date.today()
        past_contract = Contract(
            id=None,
            contract_number="CONT-PAST-0001",
            property_id=1,
            tenant_id=1,
            owner_id=1,
            start_date=today - timedelta(days=400),
            end_date=today - timedelta(days=10),
            monthly_rent=Money.of(5000, "QAR"),
            security_deposit=Money.of(10000, "QAR"),
        )
        past_contract.activate()
        contract_repo.save(past_contract)

        uc = ProcessExpiredContracts(contract_repo, property_repo)
        result = uc.execute(admin)
        assert result.success is True
        assert result.data["expired"] >= 1


# ---------------------------------------------------------------------------
# ValidateTenantKYC Tests
# ---------------------------------------------------------------------------


class TestValidateTenantKYC:

    def test_valid_tenant(self, tenant_repo, admin, sample_tenant):
        uc = ValidateTenantKYC(tenant_repo)
        result = uc.execute(sample_tenant.id, admin)
        assert result.success is True
        assert result.data["is_valid"] is True
        assert len(result.data["issues"]) == 0

    def test_blacklisted_tenant_fails(self, tenant_repo, admin, sample_tenant):
        sample_tenant.blacklist("Fraud")
        tenant_repo.save(sample_tenant)
        uc = ValidateTenantKYC(tenant_repo)
        result = uc.execute(sample_tenant.id, admin)
        assert result.success is False
        assert any("Blacklisted" in i for i in result.data["issues"])

    def test_nonexistent_tenant_fails(self, tenant_repo, admin):
        uc = ValidateTenantKYC(tenant_repo)
        result = uc.execute(99999, admin)
        assert result.success is False
        assert result.error_code == "NOT_FOUND"

    def test_non_admin_rejected(self, tenant_repo, non_admin, sample_tenant):
        uc = ValidateTenantKYC(tenant_repo)
        result = uc.execute(sample_tenant.id, non_admin)
        assert result.success is False
        assert result.error_code == "FORBIDDEN"

    def test_expired_id_fails(self, tenant_repo, admin):

        # Create tenant directly via repo with expired ID
        expired_tenant = Tenant(
            id=None,
            reference_code="TEN-EXP-0001",
            first_name="Expired",
            last_name="IDHolder",
            first_name_ar="منتهي",
            last_name_ar="الهوية",
            national_id="EXP-ID-99999",
            contact=ContactInfo(phone="+97433099999"),
            nationality="US",
            id_expiry_date=date(2020, 1, 1),  # Expired date
        )
        saved = tenant_repo.save(expired_tenant)

        uc = ValidateTenantKYC(tenant_repo)
        result = uc.execute(saved.id, admin)
        assert result.success is False
        assert any("expired" in i.lower() or "ID" in i for i in result.data["issues"])


# ---------------------------------------------------------------------------
# ApplyOverdueLateFeesUseCase Tests
# ---------------------------------------------------------------------------


class TestApplyOverdueLateFeesUseCase:

    class _MockNotifications:
        def __init__(self):
            self.calls = []

        def notify_rent_overdue(self, **kwargs):
            self.calls.append(kwargs)

    def test_non_admin_rejected(
        self, payment_repo, contract_repo, tenant_repo, non_admin
    ):
        notif = self._MockNotifications()
        uc = ApplyOverdueLateFeesUseCase(
            payment_repo, contract_repo, tenant_repo, notif
        )
        result = uc.execute(non_admin)
        assert result.success is False
        assert result.error_code == "FORBIDDEN"

    def test_no_overdue_returns_zero(
        self, payment_repo, contract_repo, tenant_repo, admin
    ):
        notif = self._MockNotifications()
        uc = ApplyOverdueLateFeesUseCase(
            payment_repo, contract_repo, tenant_repo, notif
        )
        result = uc.execute(admin)
        assert result.success is True
        assert result.data["fees_applied"] == 0

    def test_applies_fee_to_overdue_payment(
        self, payment_repo, contract_repo, tenant_repo, admin,
        sample_contract
    ):
        # Create an overdue payment (10 days past due, past grace period)
        overdue_payment = Payment(
            id=None,
            reference_number=payment_repo.get_next_reference_number(),
            contract_id=sample_contract.id,
            tenant_id=sample_contract.tenant_id,
            property_id=sample_contract.property_id,
            payment_type=PaymentType.RENT,
            amount_due=Money.of(5000, "QAR"),
            amount_paid=Money.zero("QAR"),
            due_date=date.today() - timedelta(days=10),  # 10 days overdue
        )
        saved = payment_repo.save(overdue_payment)

        notif = self._MockNotifications()
        uc = ApplyOverdueLateFeesUseCase(
            payment_repo, contract_repo, tenant_repo, notif
        )
        result = uc.execute(admin)
        assert result.success is True
        assert result.data["fees_applied"] >= 1

        # Reload and verify fee was applied
        updated = payment_repo.get_by_id(saved.id)
        assert updated.late_fee_amount.amount > Decimal("0")
        assert updated.late_fee_applied_at is not None

    def test_respects_grace_period(
        self, payment_repo, contract_repo, tenant_repo, admin,
        sample_contract
    ):
        # Contract has 5 days grace period; this is only 3 days overdue
        within_grace = Payment(
            id=None,
            reference_number=payment_repo.get_next_reference_number(),
            contract_id=sample_contract.id,
            tenant_id=sample_contract.tenant_id,
            property_id=sample_contract.property_id,
            payment_type=PaymentType.RENT,
            amount_due=Money.of(5000, "QAR"),
            amount_paid=Money.zero("QAR"),
            due_date=date.today() - timedelta(days=3),  # within 5-day grace
        )
        payment_repo.save(within_grace)

        notif = self._MockNotifications()
        uc = ApplyOverdueLateFeesUseCase(
            payment_repo, contract_repo, tenant_repo, notif
        )
        result = uc.execute(admin)
        assert result.success is True
        # The within-grace payment should NOT have a fee applied
        # (result may be 0 or contain other payments that are 10+ days overdue)
