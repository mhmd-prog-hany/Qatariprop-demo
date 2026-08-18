"""
tests/unit/domain/test_money.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for the Money value object.
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from domain.value_objects.money import Money


class TestMoneyCreation:
    def test_create_qar(self):
        m = Money(Decimal("5000"), "QAR")
        assert m.amount == Decimal("5000.00")
        assert m.currency == "QAR"

    def test_currency_normalized_to_uppercase(self):
        m = Money(Decimal("100"), "usd")
        assert m.currency == "USD"

    def test_amount_quantized_to_2_decimals(self):
        m = Money(Decimal("5000.555"), "QAR")
        assert m.amount == Decimal("5000.56")

    def test_kuwaiti_dinar_has_3_decimals(self):
        m = Money(Decimal("100.5555"), "KWD")
        assert m.amount == Decimal("100.556")

    def test_invalid_currency_raises(self):
        with pytest.raises(ValueError, match="Unsupported currency"):
            Money(Decimal("100"), "XYZ")

    def test_factory_method_of(self):
        m = Money.of(5000, "QAR")
        assert m.amount == Decimal("5000.00")

    def test_zero_factory(self):
        m = Money.zero("QAR")
        assert m.is_zero()
        assert m.currency == "QAR"


class TestMoneyArithmetic:
    def test_addition(self):
        a = Money.of(3000, "QAR")
        b = Money.of(2000, "QAR")
        result = a + b
        assert result.amount == Decimal("5000.00")
        assert result.currency == "QAR"

    def test_subtraction(self):
        a = Money.of(5000, "QAR")
        b = Money.of(2000, "QAR")
        assert (a - b).amount == Decimal("3000.00")

    def test_multiplication_by_scalar(self):
        m = Money.of(1000, "QAR")
        assert (m * 12).amount == Decimal("12000.00")

    def test_division_by_scalar(self):
        m = Money.of(12000, "QAR")
        assert (m / 12).amount == Decimal("1000.00")

    def test_division_by_zero_raises(self):
        with pytest.raises(ZeroDivisionError):
            Money.of(1000, "QAR") / 0

    def test_currency_mismatch_raises(self):
        with pytest.raises(ValueError, match="Currency mismatch"):
            Money.of(1000, "QAR") + Money.of(1000, "USD")

    def test_negation(self):
        m = Money.of(1000, "QAR")
        assert (-m).amount == Decimal("-1000.00")

    def test_abs(self):
        m = Money(Decimal("-500"), "QAR")
        assert abs(m).amount == Decimal("500.00")


class TestMoneyComparison:
    def test_equality(self):
        assert Money.of(1000, "QAR") == Money.of(1000, "QAR")

    def test_inequality_amount(self):
        assert Money.of(1000, "QAR") != Money.of(2000, "QAR")

    def test_inequality_currency(self):
        assert Money.of(1000, "QAR") != Money.of(1000, "USD")

    def test_less_than(self):
        assert Money.of(1000, "QAR") < Money.of(2000, "QAR")

    def test_greater_than(self):
        assert Money.of(2000, "QAR") > Money.of(1000, "QAR")

    def test_less_than_or_equal(self):
        assert Money.of(1000, "QAR") <= Money.of(1000, "QAR")
        assert Money.of(999, "QAR") <= Money.of(1000, "QAR")

    def test_is_positive(self):
        assert Money.of(1, "QAR").is_positive()
        assert not Money.of(0, "QAR").is_positive()
        assert not Money(Decimal("-1"), "QAR").is_positive()

    def test_is_negative(self):
        assert Money(Decimal("-1"), "QAR").is_negative()

    def test_is_zero(self):
        assert Money.zero("QAR").is_zero()
        assert not Money.of(0.01, "QAR").is_zero()


class TestMoneyPercentage:
    def test_5_percent_of_10000(self):
        m = Money.of(10000, "QAR")
        fee = m.percentage(5)
        assert fee.amount == Decimal("500.00")

    def test_add_percentage(self):
        m = Money.of(10000, "QAR")
        result = m.add_percentage(5)
        assert result.amount == Decimal("10500.00")


class TestMoneyFormatting:
    def test_str_format(self):
        m = Money.of(5000, "QAR")
        assert "QAR" in str(m)
        assert "5,000.00" in str(m)

    def test_format_with_symbol(self):
        m = Money.of(5000, "QAR")
        formatted = m.format(use_symbol=True)
        assert "ر.ق" in formatted

    def test_format_arabic(self):
        m = Money.of(5000, "QAR")
        ar = m.format_arabic()
        assert "ر.ق" in ar

    def test_serialization_round_trip(self):
        m = Money.of(12345.67, "QAR")
        d = m.to_dict()
        restored = Money.from_dict(d)
        assert restored == m


"""
tests/unit/domain/test_property.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for the Property domain entity.
"""



from domain.models.enums import PropertyStatus, PropertyType  # noqa: E402
from domain.models.property import Property  # noqa: E402
from domain.value_objects.address import Address  # noqa: E402


def make_property(**overrides) -> Property:
    defaults = {
        "id": None,
        "owner_id": 1,
        "reference_code": "PROP-2024-0001",
        "name": "Test Apartment",
        "name_ar": "شقة اختبار",
        "property_type": PropertyType.APARTMENT,
        "status": PropertyStatus.AVAILABLE,
        "address": Address(street="Test St", city="Doha"),
        "monthly_rent": Money.of(5000, "QAR"),
        "security_deposit": Money.of(10000, "QAR"),
        "bedrooms": 2,
        "bathrooms": 1,
        "area_sqm": Decimal("100"),
    }
    defaults.update(overrides)
    return Property(**defaults)


class TestPropertyCreation:
    def test_valid_property(self):
        prop = make_property()
        assert prop.name == "Test Apartment"
        assert prop.status == PropertyStatus.AVAILABLE

    def test_empty_name_raises(self):
        with pytest.raises(ValueError):
            make_property(name="")

    def test_negative_bedrooms_raises(self):
        with pytest.raises(ValueError):
            make_property(bedrooms=-1)

    def test_negative_rent_raises(self):
        with pytest.raises(ValueError):
            make_property(monthly_rent=Money(Decimal("-1"), "QAR"))


class TestPropertyStatus:
    def test_mark_occupied(self):
        prop = make_property()
        prop.mark_occupied()
        assert prop.status == PropertyStatus.OCCUPIED

    def test_mark_available(self):
        prop = make_property(status=PropertyStatus.OCCUPIED)
        prop.mark_available()
        assert prop.status == PropertyStatus.AVAILABLE

    def test_mark_maintenance(self):
        prop = make_property()
        prop.mark_under_maintenance()
        assert prop.status == PropertyStatus.MAINTENANCE

    def test_is_leasable_when_available(self):
        prop = make_property(status=PropertyStatus.AVAILABLE)
        assert prop.is_leasable()

    def test_is_not_leasable_when_occupied(self):
        prop = make_property(status=PropertyStatus.OCCUPIED)
        assert not prop.is_leasable()


class TestPropertyFinancials:
    def test_annual_rent(self):
        prop = make_property(monthly_rent=Money.of(5000, "QAR"))
        assert prop.annual_rent == Money.of(60000, "QAR")

    def test_deposit_months(self):
        prop = make_property(
            monthly_rent=Money.of(5000, "QAR"),
            security_deposit=Money.of(10000, "QAR"),
        )
        assert prop.calculate_deposit_months() == Decimal("2")


class TestPropertyMedia:
    def test_add_primary_media(self):
        prop = make_property()
        prop.add_media("photos/img1.jpg", is_primary=True)
        assert prop.primary_photo is not None
        assert prop.primary_photo.file_path == "photos/img1.jpg"

    def test_demote_old_primary(self):
        prop = make_property()
        prop.add_media("photos/img1.jpg", is_primary=True)
        prop.add_media("photos/img2.jpg", is_primary=True)
        primary = prop.primary_photo
        assert primary.file_path == "photos/img2.jpg"
        assert len([m for m in prop.media if m.is_primary]) == 1


"""
tests/unit/domain/test_contract.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for the Contract domain entity.
"""

from datetime import date, timedelta  # noqa: E402

from domain.exceptions import (  # noqa: E402
    ContractAlreadyActiveError,
    ContractNotActiveError,
    InvalidLeaseTermError,
)
from domain.models.contract import Contract  # noqa: E402
from domain.models.enums import ContractStatus, PaymentFrequency, TerminationReason  # noqa: E402


def make_contract(**overrides) -> Contract:
    today = date.today()
    defaults = {
        "id": 1,
        "contract_number": "CONT-2024-0001",
        "property_id": 1,
        "tenant_id": 1,
        "owner_id": 1,
        "start_date": today,
        "end_date": today + timedelta(days=365),
        "monthly_rent": Money.of(5000, "QAR"),
        "security_deposit": Money.of(10000, "QAR"),
    }
    defaults.update(overrides)
    return Contract(**defaults)


class TestContractCreation:
    def test_valid_contract(self):
        c = make_contract()
        assert c.status == ContractStatus.DRAFT
        assert c.duration_days == 365

    def test_end_before_start_raises(self):
        today = date.today()
        with pytest.raises(InvalidLeaseTermError):
            make_contract(start_date=today, end_date=today - timedelta(days=1))

    def test_zero_rent_raises(self):
        with pytest.raises(InvalidLeaseTermError):
            make_contract(monthly_rent=Money.of(0, "QAR"))

    def test_negative_deposit_raises(self):
        with pytest.raises(InvalidLeaseTermError):
            make_contract(security_deposit=Money(Decimal("-1"), "QAR"))


class TestContractLifecycle:
    def test_activate(self):
        c = make_contract()
        c.activate()
        assert c.status == ContractStatus.ACTIVE
        assert c.signed_at is not None

    def test_activate_twice_raises(self):
        c = make_contract()
        c.activate()
        with pytest.raises(ContractAlreadyActiveError):
            c.activate()

    def test_sign_by_both_activates(self):
        c = make_contract(status=ContractStatus.PENDING_SIGNATURE)
        c.sign_by_tenant()
        assert c.status == ContractStatus.PENDING_SIGNATURE
        c.sign_by_owner()
        assert c.status == ContractStatus.ACTIVE

    def test_terminate_active_contract(self):
        c = make_contract()
        c.activate()
        c.terminate(TerminationReason.MUTUAL_AGREEMENT, notes="Test")
        assert c.status == ContractStatus.TERMINATED
        assert c.termination_reason == TerminationReason.MUTUAL_AGREEMENT

    def test_terminate_inactive_raises(self):
        c = make_contract()  # DRAFT
        with pytest.raises(ContractNotActiveError):
            c.terminate(TerminationReason.MUTUAL_AGREEMENT)

    def test_expire(self):
        c = make_contract()
        c.activate()
        c.expire()
        assert c.status == ContractStatus.EXPIRED

    def test_renew(self):
        c = make_contract()
        c.activate()
        c.renew(new_contract_id=99)
        assert c.status == ContractStatus.RENEWED
        assert c.renewed_to_contract_id == 99


class TestContractCalculations:
    def test_days_remaining_positive(self):
        today = date.today()
        c = make_contract(
            start_date=today - timedelta(days=30),
            end_date=today + timedelta(days=60),
        )
        assert c.days_remaining == 60

    def test_days_remaining_negative_when_expired(self):
        today = date.today()
        c = make_contract(
            start_date=today - timedelta(days=400),
            end_date=today - timedelta(days=35),
        )
        assert c.days_remaining < 0

    def test_total_rent_value(self):
        c = make_contract(monthly_rent=Money.of(5000, "QAR"))
        # 365 days / 30.44 ≈ 12 months
        assert c.total_rent_value.amount > Decimal("59000")

    def test_is_fully_signed(self):
        c = make_contract()
        assert not c.is_fully_signed
        c.signed_by_tenant = True
        c.signed_by_owner = True
        assert c.is_fully_signed

    def test_next_payment_due_monthly(self):
        today = date.today()
        start = date(today.year, 1, 1)
        c = make_contract(start_date=start, payment_frequency=PaymentFrequency.MONTHLY)
        # Should return a date after today
        next_due = c.next_payment_due_date(from_date=today)
        assert next_due > today
