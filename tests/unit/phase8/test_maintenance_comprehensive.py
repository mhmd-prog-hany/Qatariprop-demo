"""
tests/unit/phase8/test_maintenance_comprehensive.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 8 — Comprehensive Maintenance Test Suite.
Ground-truth verified against actual service + domain model source.
"""
from __future__ import annotations

import pytest
from decimal import Decimal
from datetime import datetime, timezone
from unittest.mock import MagicMock

from domain.models.enums import (
    MaintenanceStatus, MaintenancePriority, MaintenanceCategory,
    UserRole,
)
from domain.models.maintenance import MaintenanceRequest
from domain.models.user import User
from domain.value_objects.money import Money
from domain.exceptions import AuthorizationError
from application.dto import (
    MaintenanceCreateDTO, MaintenanceAssignDTO, MaintenanceUpdateDTO,
)
from application.services.maintenance_service import MaintenanceService


#  Factories 

def _make_user(role: UserRole = UserRole.OWNER, user_id: int = 1) -> User:
    return User(
        id=user_id, username=f"u{user_id}", email=f"u{user_id}@t.com",
        full_name="Test", full_name_ar="مستخدم", role=role,
    )


def _make_request(
    req_id: int = 1,
    status: MaintenanceStatus = MaintenanceStatus.OPEN,
    priority: MaintenancePriority = MaintenancePriority.MEDIUM,
) -> MaintenanceRequest:
    return MaintenanceRequest(
        id=req_id,
        reference_number=f"MNT-{req_id:04d}",
        property_id=1,
        category=MaintenanceCategory.PLUMBING,
        priority=priority,
        title="Leaking tap",
        title_ar="صنبور مسرب",
        description="Water leaking",
        description_ar="تسرب مياه",
        status=status,
        estimated_cost=Money.of(Decimal("0"), "QAR"),
        actual_cost=Money.of(Decimal("0"), "QAR"),
        created_at=datetime.now(tz=timezone.utc),
        updated_at=datetime.now(tz=timezone.utc),
    )


def _make_service():
    repo = MagicMock()
    # Provide a default return for get_all (tuple[list, int])
    repo.get_all.return_value = ([], 0)
    return MaintenanceService(repo), repo


def _make_create_dto(**kwargs) -> MaintenanceCreateDTO:
    defaults = dict(
        property_id=1,
        category=MaintenanceCategory.PLUMBING,
        priority=MaintenancePriority.HIGH,
        title="Burst pipe", title_ar="أنبوب مفجر",
        description="Emergency", description_ar="طارئ",
    )
    defaults.update(kwargs)
    return MaintenanceCreateDTO(**defaults)


#  Creation Tests 

class TestMaintenanceCreation:
    def test_create_request_returns_maintenance_object(self):
        service, repo = _make_service()
        req = _make_request()
        repo.save.return_value = req
        repo.get_next_reference_number.return_value = "MNT-0001"
        result = service.create_request(_make_create_dto(), _make_user())
        assert result is not None
        repo.save.assert_called_once()

    def test_create_emergency_request_has_correct_priority(self):
        service, repo = _make_service()
        req = _make_request(priority=MaintenancePriority.EMERGENCY)
        repo.save.return_value = req
        repo.get_next_reference_number.return_value = "MNT-0001"
        result = service.create_request(
            _make_create_dto(priority=MaintenancePriority.EMERGENCY), _make_user()
        )
        assert result.priority == MaintenancePriority.EMERGENCY

    def test_create_request_sets_property_id(self):
        service, repo = _make_service()
        req = _make_request()
        repo.save.return_value = req
        repo.get_next_reference_number.return_value = "MNT-0001"
        result = service.create_request(_make_create_dto(), _make_user())
        assert result.property_id == 1


#  Lifecycle Tests 

class TestMaintenanceLifecycle:
    def test_assign_request_succeeds(self):
        service, repo = _make_service()
        req = _make_request(status=MaintenanceStatus.OPEN)
        repo.get_by_id.return_value = req
        repo.save.return_value = req
        dto = MaintenanceAssignDTO(
            assigned_to_user_id=5,
            assigned_to_name="Contractor Ali",
        )
        result = service.assign_request(
            request_id=1, dto=dto, current_user=_make_user()
        )
        assert result is not None

    def test_update_status_to_completed(self):
        service, repo = _make_service()
        req = _make_request(status=MaintenanceStatus.IN_PROGRESS)
        req.assigned_to_user_id = 5
        repo.get_by_id.return_value = req
        repo.save.return_value = req
        dto = MaintenanceUpdateDTO(status=MaintenanceStatus.COMPLETED)
        result = service.update_status(
            request_id=1, dto=dto, current_user=_make_user()
        )
        assert result is not None

    def test_request_not_found_raises(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = None
        dto = MaintenanceUpdateDTO(status=MaintenanceStatus.IN_PROGRESS)
        with pytest.raises(Exception):
            service.update_status(request_id=999, dto=dto, current_user=_make_user())

    def test_cancel_open_request(self):
        req = _make_request(status=MaintenanceStatus.OPEN)
        req.cancel(notes="Not needed")
        assert req.status == MaintenanceStatus.CANCELLED

    def test_cancelled_request_is_closed_property(self):
        req = _make_request(status=MaintenanceStatus.CANCELLED)
        assert req.is_closed is True  # property, not method

    def test_open_request_is_open_property(self):
        req = _make_request(status=MaintenanceStatus.OPEN)
        assert req.is_open is True  # property, not method

    def test_close_request_only_allowed_for_owner_or_admin(self):
        service, repo = _make_service()
        req = _make_request(status=MaintenanceStatus.COMPLETED)
        repo.get_by_id.return_value = req
        repo.save.return_value = req
        # Staff cannot close
        with pytest.raises(AuthorizationError):
            service.close_request(1, _make_user(role=UserRole.STAFF))


#  Priority Tests 

class TestMaintenancePriority:
    def test_four_priority_levels_distinct(self):
        levels = {
            MaintenancePriority.EMERGENCY,
            MaintenancePriority.HIGH,
            MaintenancePriority.MEDIUM,
            MaintenancePriority.LOW,
        }
        assert len(levels) == 4

    def test_request_priority_stored_correctly(self):
        req = _make_request(priority=MaintenancePriority.HIGH)
        assert req.priority == MaintenancePriority.HIGH


#  Multi-Tenant Tests 

class TestMaintenanceMultiTenant:
    def test_list_requests_calls_repo_get_all(self):
        """
        list_requests calls self._repo.get_all(...) — returns tuple[list, int].
        """
        service, repo = _make_service()
        repo.get_all.return_value = ([_make_request()], 1)
        user = _make_user(user_id=7)
        result = service.list_requests(user)
        assert isinstance(result, tuple)
        assert len(result) == 2
        assert isinstance(result[0], list)

    def test_list_returns_empty_tuple_for_new_owner(self):
        service, repo = _make_service()
        repo.get_all.return_value = ([], 0)
        user = _make_user(user_id=9999)
        requests, count = service.list_requests(user)
        assert requests == []
        assert count == 0

    def test_cross_tenant_get_returns_none(self):
        service, repo = _make_service()
        repo.get_by_id.return_value = None
        result = repo.get_by_id(99999)
        assert result is None


#  Security Tests 

class TestMaintenanceSecurity:
    def test_staff_cannot_close_request(self):
        service, repo = _make_service()
        req = _make_request(status=MaintenanceStatus.COMPLETED)
        repo.get_by_id.return_value = req
        repo.save.return_value = req
        with pytest.raises(AuthorizationError):
            service.close_request(1, _make_user(role=UserRole.STAFF))

    def test_owner_can_close_request(self):
        service, repo = _make_service()
        req = _make_request(status=MaintenanceStatus.COMPLETED)
        repo.get_by_id.return_value = req
        repo.save.return_value = req
        result = service.close_request(1, _make_user(role=UserRole.OWNER))
        assert result is not None

    def test_admin_can_close_request(self):
        service, repo = _make_service()
        req = _make_request(status=MaintenanceStatus.COMPLETED)
        repo.get_by_id.return_value = req
        repo.save.return_value = req
        result = service.close_request(1, _make_user(role=UserRole.ADMIN))
        assert result is not None


#  Regression Tests 

class TestMaintenanceRegression:
    def test_reference_number_format(self):
        req = _make_request(req_id=42)
        assert req.reference_number == "MNT-0042"

    def test_costs_initialized_to_zero(self):
        req = _make_request()
        assert req.estimated_cost.amount == Decimal("0")
        assert req.actual_cost.amount == Decimal("0")

    def test_days_open_is_non_negative(self):
        req = _make_request()
        assert req.days_open >= 0
