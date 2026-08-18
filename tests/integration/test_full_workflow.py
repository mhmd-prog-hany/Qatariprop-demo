"""
tests/integration/test_full_workflow.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Integration tests covering full end-to-end workflows.
Tests the complete property management lifecycle.
"""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest

from application.dto import (
    ContractCreateDTO,
    ContractTerminateDTO,
    PaymentCreateDTO,
    PaymentRecordDTO,
    PropertyCreateDTO,
    TenantCreateDTO,
)
from domain.exceptions import BusinessRuleViolationError
from domain.models.enums import (
    PaymentMethod,
    PaymentStatus,
    PaymentType,
    PropertyStatus,
    PropertyType,
    TerminationReason,
)


@pytest.fixture
def full_setup(
    auth_service, property_service, tenant_service,
    contract_service, payment_service,
    user_repo, password_hasher, session_store
):
    """Return all services in a bundle."""
    return {
        "auth": auth_service,
        "props": property_service,
        "tenants": tenant_service,
        "contracts": contract_service,
        "payments": payment_service,
    }


class TestFullLeaseWorkflow:
    """Test the complete lifecycle: register → property → tenant → contract → pay → terminate."""

    def test_complete_lease_lifecycle(self, full_setup, admin_user, owner_user):
        svc = full_setup

        # 1. Create property
        prop_dto = PropertyCreateDTO(
            name="Integration Test Apt",
            name_ar="شقة اختبار تكاملي",
            property_type=PropertyType.APARTMENT,
            owner_id=owner_user.id,
            street="Integration Street",
            zone="Test Zone",
            city="Doha",
            monthly_rent=Decimal("6000"),
            security_deposit=Decimal("12000"),
            currency="QAR",
            bedrooms=2,
            bathrooms=2,
            area_sqm=Decimal("120"),
        )
        prop = svc["props"].create_property(prop_dto, admin_user)
        assert prop.status == PropertyStatus.AVAILABLE

        # 2. Register tenant
        tenant_dto = TenantCreateDTO(
            first_name="Integration",
            last_name="Tenant",
            first_name_ar="مستأجر",
            last_name_ar="تكاملي",
            national_id="INT-12345678",
            phone="+97433888001",
            email="integration@test.com",
            nationality="EG",
        )
        tenant = svc["tenants"].create_tenant(tenant_dto, admin_user)
        assert tenant.id is not None

        # 3. Create and activate contract
        today = date.today()
        contract_dto = ContractCreateDTO(
            property_id=prop.id,
            tenant_id=tenant.id,
            owner_id=owner_user.id,
            start_date=today,
            end_date=today + timedelta(days=365),
            monthly_rent=Decimal("6000"),
            security_deposit=Decimal("12000"),
            currency="QAR",
            grace_period_days=5,
            late_fee_percentage=Decimal("5.0"),
        )
        contract = svc["contracts"].create_contract(contract_dto, admin_user)
        assert contract.status.value == "draft"

        contract = svc["contracts"].activate_contract(contract.id, admin_user)
        assert contract.status.value == "active"
        assert contract.signed_at is not None

        # 4. Property should now be occupied
        updated_prop = svc["props"].get_property(prop.id, admin_user)
        assert updated_prop.status == PropertyStatus.OCCUPIED

        # 5. Create and record a rent payment
        pay_dto = PaymentCreateDTO(
            contract_id=contract.id,
            tenant_id=tenant.id,
            property_id=prop.id,
            payment_type=PaymentType.RENT,
            amount=Decimal("6000"),
            currency="QAR",
            due_date=today,
            period_start=today,
            period_end=today + timedelta(days=30),
        )
        payment = svc["payments"].create_payment(pay_dto, admin_user)
        assert payment.status == PaymentStatus.PENDING

        record_dto = PaymentRecordDTO(
            amount=Decimal("6000"),
            payment_method=PaymentMethod.BANK_TRANSFER,
            transaction_reference="TXN-INT-001",
        )
        paid = svc["payments"].record_payment(payment.id, record_dto, admin_user)
        assert paid.status == PaymentStatus.PAID
        assert paid.amount_paid.amount == Decimal("6000.00")

        # 6. Terminate contract
        term_dto = ContractTerminateDTO(
            reason=TerminationReason.MUTUAL_AGREEMENT,
            notes="Integration test termination",
        )
        terminated = svc["contracts"].terminate_contract(contract.id, term_dto, admin_user)
        assert terminated.status.value == "terminated"

        # 7. Property should be available again
        final_prop = svc["props"].get_property(prop.id, admin_user)
        assert final_prop.status == PropertyStatus.AVAILABLE


class TestOccupancyConstraints:
    """Test that business rules around occupancy are enforced."""

    def test_cannot_lease_occupied_property(
        self, full_setup, admin_user, owner_user, sample_property, sample_tenant
    ):
        svc = full_setup
        today = date.today()

        # First contract — activates property
        dto1 = ContractCreateDTO(
            property_id=sample_property.id,
            tenant_id=sample_tenant.id,
            owner_id=owner_user.id,
            start_date=today,
            end_date=today + timedelta(days=365),
            monthly_rent=Decimal("5000"),
            security_deposit=Decimal("10000"),
            currency="QAR",
        )
        c1 = svc["contracts"].create_contract(dto1, admin_user)
        svc["contracts"].activate_contract(c1.id, admin_user)

        # Register another tenant
        t2_dto = TenantCreateDTO(
            first_name="Second",
            last_name="Tenant",
            national_id="SEC-99999",
            phone="+97433777001",
            nationality="JO",
        )
        tenant2 = svc["tenants"].create_tenant(t2_dto, admin_user)

        # Try to create overlapping contract — should fail
        dto2 = ContractCreateDTO(
            property_id=sample_property.id,
            tenant_id=tenant2.id,
            owner_id=owner_user.id,
            start_date=today + timedelta(days=30),
            end_date=today + timedelta(days=400),
            monthly_rent=Decimal("5500"),
            security_deposit=Decimal("11000"),
            currency="QAR",
        )
        with pytest.raises(BusinessRuleViolationError):
            svc["contracts"].create_contract(dto2, admin_user)


class TestPaymentWorkflow:
    """Test payment recording and late fee scenarios."""

    def test_partial_payment_updates_status(
        self, full_setup, admin_user, sample_contract, sample_tenant
    ):
        svc = full_setup
        today = date.today()

        pay_dto = PaymentCreateDTO(
            contract_id=sample_contract.id,
            tenant_id=sample_tenant.id,
            property_id=sample_contract.property_id,
            payment_type=PaymentType.RENT,
            amount=Decimal("5000"),
            currency="QAR",
            due_date=today,
        )
        payment = svc["payments"].create_payment(pay_dto, admin_user)

        # Pay only half
        record_dto = PaymentRecordDTO(
            amount=Decimal("2500"),
            payment_method=PaymentMethod.CASH,
        )
        partial = svc["payments"].record_payment(payment.id, record_dto, admin_user)
        assert partial.status == PaymentStatus.PARTIAL
        assert partial.amount_paid.amount == Decimal("2500.00")
        assert partial.amount_outstanding.amount == Decimal("2500.00")

        # Pay the rest
        record_dto2 = PaymentRecordDTO(
            amount=Decimal("2500"),
            payment_method=PaymentMethod.BANK_TRANSFER,
        )
        fully_paid = svc["payments"].record_payment(payment.id, record_dto2, admin_user)
        assert fully_paid.status == PaymentStatus.PAID
        assert fully_paid.amount_outstanding.is_zero()

    def test_waive_payment(self, full_setup, admin_user, sample_contract, sample_tenant):
        svc = full_setup
        today = date.today()

        pay_dto = PaymentCreateDTO(
            contract_id=sample_contract.id,
            tenant_id=sample_tenant.id,
            property_id=sample_contract.property_id,
            payment_type=PaymentType.RENT,
            amount=Decimal("5000"),
            currency="QAR",
            due_date=today,
        )
        payment = svc["payments"].create_payment(pay_dto, admin_user)
        waived = svc["payments"].waive_payment(payment.id, "Goodwill waiver", admin_user)
        assert waived.status == PaymentStatus.WAIVED


class TestTenantConstraints:
    """Test tenant business rule enforcement."""

    def test_blacklisted_tenant_cannot_lease(
        self, full_setup, admin_user, owner_user, sample_property
    ):
        svc = full_setup
        # Create and blacklist a tenant
        t_dto = TenantCreateDTO(
            first_name="Bad",
            last_name="Tenant",
            national_id="BL-12345",
            phone="+97433666001",
            nationality="US",
        )
        bad_tenant = svc["tenants"].create_tenant(t_dto, admin_user)
        svc["tenants"].blacklist_tenant(bad_tenant.id, "Payment fraud", admin_user)

        # Try to create contract
        today = date.today()
        c_dto = ContractCreateDTO(
            property_id=sample_property.id,
            tenant_id=bad_tenant.id,
            owner_id=owner_user.id,
            start_date=today,
            end_date=today + timedelta(days=365),
            monthly_rent=Decimal("5000"),
            security_deposit=Decimal("10000"),
            currency="QAR",
        )
        with pytest.raises(BusinessRuleViolationError):
            svc["contracts"].create_contract(c_dto, admin_user)


class TestContractRenewal:
    """Test contract renewal workflow."""

    def test_renew_contract_creates_new(
        self, full_setup, admin_user, owner_user,
        sample_contract, contract_service
    ):
        svc = full_setup
        new_start = sample_contract.end_date
        new_end = new_start + timedelta(days=365)

        from application.dto import ContractRenewDTO
        renew_dto = ContractRenewDTO(
            new_start_date=new_start,
            new_end_date=new_end,
            new_monthly_rent=Decimal("5500"),
            notes="Annual renewal with 10% increase",
        )
        old_contract, new_contract = svc["contracts"].renew_contract(
            sample_contract.id, renew_dto, admin_user
        )

        assert old_contract.status.value == "renewed"
        assert new_contract.status.value == "active"
        assert new_contract.monthly_rent.amount == Decimal("5500.00")
        assert new_contract.parent_contract_id == sample_contract.id
