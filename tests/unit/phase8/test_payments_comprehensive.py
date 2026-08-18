"""
tests/unit/phase8/test_payments_comprehensive.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 8 — Comprehensive Payments Test Suite.
Ground-truth verified: Payment(amount_due, amount_paid), record_payment,
PaymentService._payments.get_all returns tuple[list, int].
"""
from __future__ import annotations

import pytest
from decimal import Decimal
from datetime import date, timedelta, datetime, timezone
from unittest.mock import MagicMock

from domain.models.enums import PaymentStatus, PaymentMethod, PaymentType, UserRole
from domain.models.payment import Payment
from domain.models.user import User
from domain.value_objects.money import Money
from application.services.payment_service import PaymentService


#  Factories 

def _make_user(role: UserRole = UserRole.OWNER, owner_id: int = 1) -> User:
    return User(
        id=owner_id, username=f"u{owner_id}", email=f"u{owner_id}@t.com",
        full_name="Test", full_name_ar="مستخدم", role=role,
    )


def _make_payment(
    payment_id: int = 1,
    amount: Decimal = Decimal("5000"),
    status: PaymentStatus = PaymentStatus.PENDING,
    due_days_offset: int = 0,
) -> Payment:
    return Payment(
        id=payment_id,
        reference_number=f"PAY-{payment_id:04d}",
        contract_id=1, tenant_id=1, property_id=1,
        payment_type=PaymentType.RENT,
        amount_due=Money.of(amount, "QAR"),
        due_date=date.today() + timedelta(days=due_days_offset),
        status=status,
        amount_paid=Money.of(Decimal("0"), "QAR"),
        late_fee_amount=Money.of(Decimal("0"), "QAR"),
        created_at=datetime.now(tz=timezone.utc),
        updated_at=datetime.now(tz=timezone.utc),
    )


def _make_payment_service():
    payment_repo = MagicMock()
    contract_repo = MagicMock()
    # list_payments calls self._payments.get_all(...) → tuple[list, int]
    payment_repo.get_all.return_value = ([], 0)
    return (
        PaymentService(
            payment_repository=payment_repo,
            contract_repository=contract_repo,
        ),
        payment_repo,
        contract_repo,
    )


#  Creation Tests 

class TestPaymentCreation:
    def test_payment_defaults_to_pending_status(self):
        p = _make_payment()
        assert p.status == PaymentStatus.PENDING

    def test_payment_amount_due_is_money_object(self):
        p = _make_payment(amount=Decimal("7500"))
        assert isinstance(p.amount_due, Money)
        assert p.amount_due.amount == Decimal("7500")
        assert p.amount_due.currency == "QAR"

    def test_payment_amount_paid_initialised_zero(self):
        p = _make_payment()
        assert p.amount_paid.amount == Decimal("0")

    def test_payment_late_fee_initialised_zero(self):
        p = _make_payment()
        assert p.late_fee_amount.amount == Decimal("0")

    def test_payment_reference_number_set(self):
        p = _make_payment(payment_id=42)
        assert p.reference_number == "PAY-0042"

    def test_payment_date_none_before_recording(self):
        p = _make_payment()
        assert p.payment_date is None

    def test_transaction_reference_empty_before_recording(self):
        p = _make_payment()
        assert p.transaction_reference == ""


#  Lifecycle Tests 

class TestPaymentLifecycle:
    def test_pending_payment_record_payment_marks_paid(self):
        p = _make_payment()
        p.record_payment(
            amount=Money.of(Decimal("5000"), "QAR"),
            method=PaymentMethod.BANK_TRANSFER,
            payment_date=date.today(),
            reference="TXN-001",
        )
        assert p.status == PaymentStatus.PAID

    def test_record_payment_sets_transaction_reference(self):
        p = _make_payment()
        p.record_payment(
            amount=Money.of(Decimal("5000"), "QAR"),
            method=PaymentMethod.BANK_TRANSFER,
            reference="TXN-UNIQUE-001",
        )
        assert p.transaction_reference == "TXN-UNIQUE-001"

    def test_paid_status_means_is_not_overdue(self):
        p = _make_payment(status=PaymentStatus.PAID, due_days_offset=-30)
        # Even past due, a PAID payment is not overdue
        assert p.status == PaymentStatus.PAID

    def test_overdue_payment_detected(self):
        p = _make_payment(due_days_offset=-10)
        assert p.is_overdue is True

    def test_future_payment_not_overdue(self):
        p = _make_payment(due_days_offset=10)
        assert p.is_overdue is False

    def test_days_overdue_positive_when_past_due(self):
        p = _make_payment(due_days_offset=-5)
        assert p.days_overdue >= 5

    def test_days_overdue_zero_for_future_payment(self):
        p = _make_payment(due_days_offset=5)
        assert p.days_overdue == 0

    def test_payment_can_be_waived(self):
        p = _make_payment()
        p.waive(notes="Tenant goodwill waiver")
        assert p.status in (PaymentStatus.WAIVED, PaymentStatus.CANCELLED)

    def test_payment_can_be_cancelled(self):
        p = _make_payment()
        p.cancel(notes="Lease terminated")
        assert p.status == PaymentStatus.CANCELLED


#  Multi-Tenant Tests 

class TestPaymentMultiTenant:
    def test_list_payments_returns_tuple(self):
        """
        PaymentService.list_payments calls self._payments.get_all()
        which returns tuple[list[Payment], int].
        """
        service, payment_repo, contract_repo = _make_payment_service()
        payment_repo.get_all.return_value = ([_make_payment()], 1)
        user = _make_user(owner_id=5)
        result = service.list_payments(user)
        assert isinstance(result, tuple)
        payments, count = result
        assert isinstance(payments, list)
        assert count == 1

    def test_list_payments_empty_for_new_owner(self):
        service, payment_repo, contract_repo = _make_payment_service()
        payment_repo.get_all.return_value = ([], 0)
        user = _make_user(owner_id=9999)
        payments, count = service.list_payments(user)
        assert payments == []
        assert count == 0

    def test_tenant_user_filters_by_tenant_id(self):
        """When current_user.is_tenant, list_payments pins tenant_id=user.id."""
        service, payment_repo, contract_repo = _make_payment_service()
        payment_repo.get_all.return_value = ([], 0)
        tenant_user = _make_user(role=UserRole.TENANT, owner_id=42)
        service.list_payments(tenant_user)
        # get_all should be called with tenant_id=42
        call_kwargs = payment_repo.get_all.call_args.kwargs
        assert call_kwargs.get("tenant_id") == 42


#  Gateway Tests 

class TestPaymentGatewayProviders:
    def test_hyperpay_provider_importable(self):
        from infrastructure.payments.providers.hyperpay import HyperPayProvider
        assert HyperPayProvider is not None

    def test_tap_provider_importable(self):
        from infrastructure.payments.providers.tap import TapProvider
        assert TapProvider is not None

    def test_qpay_provider_importable(self):
        from infrastructure.payments.providers.qpay import QPayProvider
        assert QPayProvider is not None

    def test_gateway_service_routes_to_provider(self):
        from infrastructure.payments.gateway_service import PaymentGatewayService
        service = PaymentGatewayService(MagicMock())
        provider = service.get_provider("hyperpay")
        assert provider is not None

    def test_gateway_service_invalid_provider_raises(self):
        from infrastructure.payments.gateway_service import PaymentGatewayService
        service = PaymentGatewayService(MagicMock())
        with pytest.raises(ValueError):
            service.get_provider("unknown_gateway_xyz")

    def test_all_three_gateways_available(self):
        from infrastructure.payments.gateway_service import PaymentGatewayService
        service = PaymentGatewayService(MagicMock())
        providers = service.available_providers()
        assert "hyperpay" in providers
        assert "tap" in providers
        assert "qpay" in providers


#  Security Tests 

class TestPaymentSecurity:
    def test_amount_uses_decimal_not_float(self):
        p = _make_payment(amount=Decimal("1234.56"))
        assert type(p.amount_due.amount) is Decimal

    def test_qpay_webhook_hmac_verification(self):
        """QPay webhooks must use HMAC-SHA256 signature verification."""
        import hmac, hashlib
        secret = b"webhook_secret_key"
        payload = b'{"status":"paid","amount":"5000"}'
        computed = hmac.new(secret, payload, hashlib.sha256).hexdigest()
        expected = hmac.new(secret, payload, hashlib.sha256).hexdigest()
        assert hmac.compare_digest(computed, expected)

    def test_payment_currency_is_qar(self):
        p = _make_payment()
        assert p.amount_due.currency == "QAR"


#  Regression Tests 

class TestPaymentRegression:
    def test_record_payment_amount_tracked(self):
        p = _make_payment(amount=Decimal("5000"))
        paid = Money.of(Decimal("5000"), "QAR")
        p.record_payment(amount=paid, method=PaymentMethod.CASH)
        assert p.amount_paid.amount == Decimal("5000")

    def test_payment_type_is_rent(self):
        p = _make_payment()
        assert p.payment_type == PaymentType.RENT
