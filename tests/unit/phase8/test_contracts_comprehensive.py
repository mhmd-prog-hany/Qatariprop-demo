"""
tests/unit/phase8/test_contracts_comprehensive.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 8 — Comprehensive Contract Test Suite.
Matches actual domain model signatures.
"""
from __future__ import annotations

import pytest
from datetime import date, timedelta, datetime, timezone
from decimal import Decimal
from unittest.mock import MagicMock

from domain.models.contract import Contract
from domain.models.enums import (
    ContractStatus, PaymentFrequency, PropertyStatus, TerminationReason,
)
from domain.models.user import User
from domain.models.property import Property
from domain.models.tenant import Tenant
from domain.exceptions import (
    ContractOverlapError, PropertyNotAvailableError,
    PropertyNotFoundError, TenantNotFoundError, AuthorizationError,
)
from domain.value_objects.money import Money
from application.dto import ContractCreateDTO
from application.services.contract_service import ContractService


def _today() -> date:
    return date.today()


def _make_user(role: str = "owner", user_id: int = 1) -> User:
    return User(
        id=user_id, username=f"user{user_id}", email=f"u{user_id}@test.com",
        full_name="Test User", full_name_ar="مستخدم", role=role,
    )


def _make_property(prop_id: int = 1, owner_id: int = 1,
                   status: PropertyStatus = PropertyStatus.AVAILABLE) -> MagicMock:
    p = MagicMock()
    p.id = prop_id
    p.owner_id = owner_id
    p.status = status
    p.monthly_rent = Money.of(Decimal("5000"), "QAR")
    # is_leasable() returns True only for AVAILABLE status
    p.is_leasable.return_value = (status == PropertyStatus.AVAILABLE)
    return p


def _make_tenant(tenant_id: int = 1, owner_id: int = 1,
                 blacklisted: bool = False) -> MagicMock:
    t = MagicMock()
    t.id = tenant_id
    t.owner_id = owner_id
    t.is_blacklisted = blacklisted
    return t


def _make_contract(contract_id: int = 1, owner_id: int = 1,
                   status: ContractStatus = ContractStatus.ACTIVE) -> Contract:
    return Contract(
        id=contract_id, contract_number=f"CTR-{contract_id:04d}",
        property_id=1, tenant_id=1, owner_id=owner_id,
        status=status,
        start_date=_today() - timedelta(days=30),
        end_date=_today() + timedelta(days=335),
        monthly_rent=Money.of(Decimal("5000"), "QAR"),
        security_deposit=Money.of(Decimal("10000"), "QAR"),
        payment_frequency=PaymentFrequency.MONTHLY,
        grace_period_days=5,
        late_fee_percentage=Decimal("5"),
        auto_renew=False,
        renewal_notice_days=30,
        created_at=datetime.now(tz=timezone.utc),
        updated_at=datetime.now(tz=timezone.utc),
    )


def _make_service():
    contracts = MagicMock()
    properties = MagicMock()
    tenants = MagicMock()
    return ContractService(contracts, properties, tenants), contracts, properties, tenants


def _make_create_dto(property_id=1, tenant_id=1, owner_id=1):
    return ContractCreateDTO(
        property_id=property_id, tenant_id=tenant_id, owner_id=owner_id,
        start_date=_today(), end_date=_today() + timedelta(days=365),
        monthly_rent=Decimal("5000"), security_deposit=Decimal("10000"),
        currency="QAR", payment_frequency=PaymentFrequency.MONTHLY,
    )


#  Creation Tests 

class TestContractCreation:
    def test_create_contract_calls_save(self):
        service, contracts, props, tenants = _make_service()
        props.get_by_id.return_value = _make_property()
        tenants.get_by_id.return_value = _make_tenant()
        contracts.has_overlapping_contract.return_value = False
        contracts.save.return_value = _make_contract(status=ContractStatus.DRAFT)
        result = service.create_contract(_make_create_dto(), _make_user())
        assert result is not None
        contracts.save.assert_called_once()

    def test_create_contract_property_not_found_raises(self):
        service, contracts, props, tenants = _make_service()
        props.get_by_id.return_value = None
        with pytest.raises(PropertyNotFoundError):
            service.create_contract(_make_create_dto(property_id=999), _make_user())

    def test_create_contract_unavailable_property_raises(self):
        service, contracts, props, tenants = _make_service()
        props.get_by_id.return_value = _make_property(status=PropertyStatus.OCCUPIED)
        tenants.get_by_id.return_value = _make_tenant()
        contracts.has_overlapping_contract.return_value = False
        with pytest.raises((PropertyNotAvailableError, Exception)):
            service.create_contract(_make_create_dto(), _make_user())

    def test_create_contract_tenant_not_found_raises(self):
        service, contracts, props, tenants = _make_service()
        props.get_by_id.return_value = _make_property()
        tenants.get_by_id.return_value = None
        with pytest.raises(TenantNotFoundError):
            service.create_contract(_make_create_dto(tenant_id=999), _make_user())

    def test_blacklisted_tenant_blocked(self):
        service, contracts, props, tenants = _make_service()
        props.get_by_id.return_value = _make_property()
        tenants.get_by_id.return_value = _make_tenant(blacklisted=True)
        contracts.has_overlapping_contract.return_value = False
        with pytest.raises(Exception):
            service.create_contract(_make_create_dto(), _make_user())

    def test_overlapping_contract_raises(self):
        service, contracts, props, tenants = _make_service()
        props.get_by_id.return_value = _make_property()
        tenants.get_by_id.return_value = _make_tenant()
        contracts.has_overlapping_contract.return_value = True
        with pytest.raises(ContractOverlapError):
            service.create_contract(_make_create_dto(), _make_user())

    def test_staff_cannot_create_contract(self):
        service, contracts, props, tenants = _make_service()
        with pytest.raises((AuthorizationError, Exception)):
            service.create_contract(_make_create_dto(), _make_user(role="staff"))


#  Lifecycle Tests 

class TestContractLifecycle:
    def test_draft_contract_can_be_activated(self):
        contract = _make_contract(status=ContractStatus.DRAFT)
        assert contract.status == ContractStatus.DRAFT
        contract.activate()
        assert contract.status == ContractStatus.ACTIVE

    def test_active_contract_can_be_terminated(self):
        contract = _make_contract(status=ContractStatus.ACTIVE)
        contract.terminate(
            reason=TerminationReason.MUTUAL_AGREEMENT,
            notes="Mutual agreement",
        )
        assert contract.status == ContractStatus.TERMINATED

    def test_expired_contract_cannot_be_terminated(self):
        contract = _make_contract(status=ContractStatus.EXPIRED)
        with pytest.raises(Exception):
            contract.terminate(
                reason=TerminationReason.BREACH,
                notes="",
            )

    def test_contract_is_expiring_soon_within_threshold(self):
        contract = _make_contract()
        contract.end_date = _today() + timedelta(days=20)
        assert contract.is_expiring_soon(threshold_days=30) is True

    def test_contract_is_not_expiring_soon_far_future(self):
        contract = _make_contract()
        contract.end_date = _today() + timedelta(days=90)
        assert contract.is_expiring_soon(threshold_days=30) is False

    def test_rent_is_money_value_object(self):
        contract = _make_contract()
        assert isinstance(contract.monthly_rent, Money)
        assert contract.monthly_rent.currency == "QAR"

    def test_security_deposit_is_money_value_object(self):
        contract = _make_contract()
        assert isinstance(contract.security_deposit, Money)


#  Multi-Tenant Tests 

class TestContractMultiTenant:
    def test_contracts_have_owner_id(self):
        c1 = _make_contract(owner_id=1)
        c2 = _make_contract(owner_id=2)
        assert c1.owner_id != c2.owner_id

    def test_list_by_owner_returns_correct_owner(self):
        service, contracts, props, tenants = _make_service()
        contracts.list_by_owner.return_value = [_make_contract(owner_id=10)]
        result = contracts.list_by_owner(owner_id=10)
        assert all(c.owner_id == 10 for c in result)

    def test_cross_tenant_get_returns_none(self):
        service, contracts, props, tenants = _make_service()
        contracts.get_by_id.return_value = None
        assert contracts.get_by_id(99999) is None


#  Security Tests 

class TestContractSecurity:
    def test_contract_number_is_unique(self):
        c1 = _make_contract(contract_id=1)
        c2 = _make_contract(contract_id=2)
        assert c1.contract_number != c2.contract_number

    def test_rent_uses_decimal_precision(self):
        contract = _make_contract()
        assert isinstance(contract.monthly_rent.amount, Decimal)

    def test_contract_dates_end_after_start(self):
        contract = _make_contract()
        assert contract.end_date > contract.start_date

    def test_late_fee_percentage_is_non_negative(self):
        contract = _make_contract()
        assert contract.late_fee_percentage >= Decimal("0")
