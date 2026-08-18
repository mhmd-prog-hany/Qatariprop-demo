"""
tests/unit/domain/test_payment_maintenance.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for Payment and MaintenanceRequest domain entities.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from domain.exceptions import MaintenanceRequestAlreadyClosedError
from domain.models.enums import (
    MaintenanceCategory,
    MaintenancePriority,
    MaintenanceStatus,
    PaymentMethod,
    PaymentStatus,
    PaymentType,
)
from domain.models.maintenance import MaintenanceRequest
from domain.models.payment import Payment
from domain.value_objects.money import Money

# ---------------------------------------------------------------------------
# Payment Tests
# ---------------------------------------------------------------------------

def make_payment(**overrides) -> Payment:
    defaults = {
        "id": 1,
        "reference_number": "PAY-2024-00001",
        "contract_id": 1,
        "tenant_id": 1,
        "property_id": 1,
        "payment_type": PaymentType.RENT,
        "amount_due": Money.of(5000, "QAR"),
        "due_date": date.today(),
    }
    defaults.update(overrides)
    return Payment(**defaults)


class TestPaymentCreation:

    def test_default_status_is_pending(self):
        p = make_payment()
        assert p.status == PaymentStatus.PENDING

    def test_amount_outstanding_equals_due_when_unpaid(self):
        p = make_payment()
        assert p.amount_outstanding == p.amount_due

    def test_is_not_overdue_when_due_today(self):
        p = make_payment(due_date=date.today())
        assert not p.is_overdue

    def test_is_overdue_when_past_due(self):
        p = make_payment(due_date=date.today() - timedelta(days=5))
        assert p.is_overdue

    def test_days_overdue_calculation(self):
        p = make_payment(due_date=date.today() - timedelta(days=7))
        assert p.days_overdue == 7

    def test_is_not_overdue_when_paid(self):
        p = make_payment(
            due_date=date.today() - timedelta(days=5),
            status=PaymentStatus.PAID,
        )
        assert not p.is_overdue


class TestPaymentRecording:

    def test_full_payment_sets_paid_status(self):
        p = make_payment()
        p.record_payment(
            amount=Money.of(5000, "QAR"),
            method=PaymentMethod.BANK_TRANSFER,
        )
        assert p.status == PaymentStatus.PAID
        assert p.is_fully_paid
        assert p.amount_outstanding.is_zero()

    def test_partial_payment_sets_partial_status(self):
        p = make_payment()
        p.record_payment(
            amount=Money.of(2500, "QAR"),
            method=PaymentMethod.CASH,
        )
        assert p.status == PaymentStatus.PARTIAL
        assert p.amount_paid.amount == Decimal("2500.00")
        assert p.amount_outstanding.amount == Decimal("2500.00")

    def test_two_partial_payments_sum_correctly(self):
        p = make_payment()
        p.record_payment(Money.of(2000, "QAR"), PaymentMethod.CASH)
        p.record_payment(Money.of(3000, "QAR"), PaymentMethod.BANK_TRANSFER)
        assert p.status == PaymentStatus.PAID
        assert p.amount_paid.amount == Decimal("5000.00")

    def test_payment_date_set_to_today_by_default(self):
        p = make_payment()
        p.record_payment(Money.of(5000, "QAR"), PaymentMethod.CASH)
        assert p.payment_date == date.today()

    def test_custom_payment_date(self):
        p = make_payment()
        custom_date = date(2024, 3, 15)
        p.record_payment(Money.of(5000, "QAR"), PaymentMethod.CASH, payment_date=custom_date)
        assert p.payment_date == custom_date

    def test_transaction_reference_stored(self):
        p = make_payment()
        p.record_payment(
            Money.of(5000, "QAR"), PaymentMethod.BANK_TRANSFER,
            reference="TXN-ABC-12345"
        )
        assert p.transaction_reference == "TXN-ABC-12345"

    def test_payment_percentage_full(self):
        p = make_payment()
        p.record_payment(Money.of(5000, "QAR"), PaymentMethod.CASH)
        assert p.payment_percentage == Decimal("100")

    def test_payment_percentage_partial(self):
        p = make_payment()
        p.record_payment(Money.of(2500, "QAR"), PaymentMethod.CASH)
        assert p.payment_percentage == Decimal("50")


class TestLateFees:

    def test_apply_late_fee_5_percent(self):
        p = make_payment()
        fee = p.apply_late_fee(Decimal("5.0"))
        assert fee.amount == Decimal("250.00")  # 5% of 5000
        assert p.late_fee_amount.amount == Decimal("250.00")
        assert p.late_fee_applied_at is not None

    def test_total_due_includes_late_fee(self):
        p = make_payment()
        p.apply_late_fee(Decimal("5.0"))
        assert p.total_due.amount == Decimal("5250.00")

    def test_overdue_status_applied_with_late_fee(self):
        p = make_payment()
        p.apply_late_fee(Decimal("5.0"))
        assert p.status == PaymentStatus.OVERDUE

    def test_waive_payment(self):
        p = make_payment()
        p.waive("Goodwill gesture")
        assert p.status == PaymentStatus.WAIVED
        assert "WAIVED" in p.notes

    def test_cancel_payment(self):
        p = make_payment()
        p.cancel("Duplicate entry")
        assert p.status == PaymentStatus.CANCELLED


# ---------------------------------------------------------------------------
# MaintenanceRequest Tests
# ---------------------------------------------------------------------------

def make_request(**overrides) -> MaintenanceRequest:
    defaults = {
        "id": 1,
        "reference_number": "MNT-2024-0001",
        "property_id": 1,
        "category": MaintenanceCategory.PLUMBING,
        "priority": MaintenancePriority.HIGH,
        "title": "Water leak in bathroom",
        "description": "Pipe under sink is leaking",
    }
    defaults.update(overrides)
    return MaintenanceRequest(**defaults)


class TestMaintenanceRequestCreation:

    def test_default_status_is_open(self):
        r = make_request()
        assert r.status == MaintenanceStatus.OPEN

    def test_empty_title_raises(self):
        with pytest.raises(ValueError):
            make_request(title="")

    def test_invalid_rating_raises(self):
        with pytest.raises(ValueError):
            make_request(tenant_rating=6)

    def test_is_open(self):
        r = make_request()
        assert r.is_open

    def test_is_not_closed(self):
        r = make_request()
        assert not r.is_closed


class TestMaintenanceLifecycle:

    def test_assign_changes_status(self):
        r = make_request()
        r.assign(user_id=5, user_name="Technician Ahmed")
        assert r.status == MaintenanceStatus.ASSIGNED
        assert r.assigned_to_user_id == 5
        assert r.assigned_to_name == "Technician Ahmed"
        assert r.assigned_at is not None

    def test_start_work(self):
        r = make_request()
        r.assign(5, "Technician")
        r.start_work()
        assert r.status == MaintenanceStatus.IN_PROGRESS

    def test_mark_pending_parts(self):
        r = make_request()
        r.mark_pending_parts("Waiting for replacement pipe")
        assert r.status == MaintenanceStatus.PENDING_PARTS

    def test_complete_request(self):
        r = make_request()
        r.assign(5, "Technician")
        r.start_work()
        r.complete(notes="Fixed the leak")
        assert r.status == MaintenanceStatus.COMPLETED
        assert r.completed_date == date.today()

    def test_complete_with_cost(self):
        r = make_request()
        cost = Money.of(500, "QAR")
        r.complete(actual_cost=cost)
        assert r.actual_cost == cost

    def test_close_request(self):
        r = make_request()
        r.assign(5, "Tech")
        r.complete()
        r.close("Tenant confirmed resolution")
        assert r.status == MaintenanceStatus.CLOSED
        assert r.is_closed

    def test_cancel_request(self):
        r = make_request()
        r.cancel("Duplicate request")
        assert r.status == MaintenanceStatus.CANCELLED

    def test_cannot_update_closed_request(self):
        r = make_request()
        r.close()
        with pytest.raises(MaintenanceRequestAlreadyClosedError):
            r.start_work()

    def test_cannot_assign_closed_request(self):
        r = make_request()
        r.close()
        with pytest.raises(MaintenanceRequestAlreadyClosedError):
            r.assign(5, "Tech")

    def test_update_history_tracked(self):
        r = make_request()
        r.assign(5, "Tech Ahmed")
        r.start_work()
        r.complete()
        assert len(r.updates) == 3
        statuses = [u.status for u in r.updates]
        assert MaintenanceStatus.ASSIGNED in statuses
        assert MaintenanceStatus.IN_PROGRESS in statuses
        assert MaintenanceStatus.COMPLETED in statuses

    def test_days_open_calculation(self):
        r = make_request()
        # Fresh request should have 0 days open
        assert r.days_open >= 0

    def test_add_feedback(self):
        r = make_request()
        r.complete()
        r.close()
        r.add_feedback(5, "Excellent work!")
        assert r.tenant_rating == 5
        assert r.tenant_feedback == "Excellent work!"
        assert r.feedback_at is not None

    def test_invalid_feedback_rating(self):
        r = make_request()
        with pytest.raises(ValueError):
            r.add_feedback(0)  # Must be 1-5

    def test_resolution_time_none_when_open(self):
        r = make_request()
        assert r.resolution_time_days is None

    def test_resolution_time_set_after_completion(self):
        r = make_request()
        r.complete()
        assert r.resolution_time_days is not None
        assert r.resolution_time_days >= 0
