"""
tests/unit/application/test_auth_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for AuthService.
"""

from __future__ import annotations

import pytest

from application.dto import UserRegisterDTO
from domain.exceptions import (
    InvalidCredentialsError,
    UserAlreadyExistsError,
)
from domain.models.enums import UserRole


class TestUserRegistration:
    def test_register_creates_user(self, auth_service):
        dto = UserRegisterDTO(
            username="newuser",
            email="new@test.com",
            password="Test@1234",
            full_name="New User",
            role=UserRole.TENANT,
            phone="+97433009001",
        )
        user = auth_service.register(dto)
        assert user.id is not None
        assert user.username == "newuser"
        assert user.role == UserRole.TENANT

    def test_duplicate_username_raises(self, auth_service):
        dto = UserRegisterDTO(
            username="dupuser",
            email="dup@test.com",
            password="Test@1234",
            full_name="Dup User",
            role=UserRole.TENANT,
            phone="+97433009002",
        )
        auth_service.register(dto)
        with pytest.raises(UserAlreadyExistsError):
            auth_service.register(dto)

    def test_register_hashes_password(self, auth_service, user_repo, password_hasher):
        dto = UserRegisterDTO(
            username="hashtest",
            email="hash@test.com",
            password="Test@1234",
            full_name="Hash Test",
            role=UserRole.TENANT,
            phone="+97433009003",
        )
        user = auth_service.register(dto)
        stored_hash = user_repo.get_password_hash(user.id)
        assert stored_hash is not None
        assert stored_hash != "Test@1234"
        assert password_hasher.verify("Test@1234", stored_hash)


class TestLogin:
    def test_login_success(self, auth_service):
        dto = UserRegisterDTO(
            username="logintest",
            email="login@test.com",
            password="Test@1234",
            full_name="Login User",
            role=UserRole.OWNER,
            phone="+97433009004",
        )
        auth_service.register(dto)
        user, token = auth_service.login("logintest", "Test@1234")
        assert user.username == "logintest"
        assert token is not None

    def test_login_by_email(self, auth_service):
        dto = UserRegisterDTO(
            username="emaillogin",
            email="emaillogin@test.com",
            password="Test@1234",
            full_name="Email Login",
            role=UserRole.TENANT,
            phone="+97433009005",
        )
        auth_service.register(dto)
        user, _token = auth_service.login("emaillogin@test.com", "Test@1234")
        assert user.username == "emaillogin"

    def test_wrong_password_raises(self, auth_service):
        dto = UserRegisterDTO(
            username="wrongpass",
            email="wrongpass@test.com",
            password="Test@1234",
            full_name="Wrong Pass",
            role=UserRole.TENANT,
            phone="+97433009006",
        )
        auth_service.register(dto)
        with pytest.raises(InvalidCredentialsError):
            auth_service.login("wrongpass", "wrongpassword")

    def test_nonexistent_user_raises(self, auth_service):
        with pytest.raises(InvalidCredentialsError):
            auth_service.login("nobody", "Test@1234")


class TestPasswordChange:
    def test_change_password_success(self, auth_service, user_repo, password_hasher):
        dto = UserRegisterDTO(
            username="changepass",
            email="changepass@test.com",
            password="Old@1234",
            full_name="Change Pass",
            role=UserRole.TENANT,
            phone="+97433009007",
        )
        user = auth_service.register(dto)
        auth_service.change_password(user.id, "Old@1234", "New@5678")
        new_hash = user_repo.get_password_hash(user.id)
        assert password_hasher.verify("New@5678", new_hash)
        assert not password_hasher.verify("Old@1234", new_hash)

    def test_wrong_current_password_raises(self, auth_service):
        dto = UserRegisterDTO(
            username="wrongcurrent",
            email="wrongcurrent@test.com",
            password="Test@1234",
            full_name="Wrong Current",
            role=UserRole.TENANT,
            phone="+97433009008",
        )
        user = auth_service.register(dto)
        with pytest.raises(InvalidCredentialsError):
            auth_service.change_password(user.id, "WrongPassword", "New@5678")


"""
tests/unit/application/test_property_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for PropertyService.
"""

from decimal import Decimal  # noqa: E402

from application.dto import PropertyCreateDTO, PropertyUpdateDTO  # noqa: E402
from domain.exceptions import AuthorizationError, PropertyNotFoundError  # noqa: E402
from domain.models.enums import FurnishingStatus, PropertyStatus, PropertyType  # noqa: E402


def make_property_dto(owner_id: int, **overrides) -> PropertyCreateDTO:
    defaults = {
        "name": "Test Property",
        "name_ar": "عقار اختبار",
        "property_type": PropertyType.APARTMENT,
        "owner_id": owner_id,
        "street": "Test Street",
        "zone": "Test Zone",
        "city": "Doha",
        "monthly_rent": Decimal("5000"),
        "security_deposit": Decimal("10000"),
        "currency": "QAR",
        "bedrooms": 2,
        "bathrooms": 1,
        "area_sqm": Decimal("100"),
        "furnishing_status": FurnishingStatus.UNFURNISHED,
    }
    defaults.update(overrides)
    return PropertyCreateDTO(**defaults)


class TestPropertyCreation:
    def test_admin_can_create(self, property_service, admin_user, owner_user):
        dto = make_property_dto(owner_user.id)
        prop = property_service.create_property(dto, admin_user)
        assert prop.id is not None
        assert prop.name == "Test Property"
        assert prop.status == PropertyStatus.AVAILABLE

    def test_owner_can_create_own_property(self, property_service, owner_user):
        dto = make_property_dto(owner_user.id)
        prop = property_service.create_property(dto, owner_user)
        assert prop.owner_id == owner_user.id

    def test_tenant_cannot_create(self, property_service, tenant_user):
        dto = make_property_dto(1)
        with pytest.raises(AuthorizationError):
            property_service.create_property(dto, tenant_user)

    def test_reference_code_generated(self, property_service, admin_user, owner_user):
        dto = make_property_dto(owner_user.id)
        prop = property_service.create_property(dto, admin_user)
        assert prop.reference_code.startswith("PROP-")

    def test_monthly_rent_stored_correctly(self, property_service, admin_user, owner_user):
        dto = make_property_dto(owner_user.id, monthly_rent=Decimal("7500"))
        prop = property_service.create_property(dto, admin_user)
        assert prop.monthly_rent.amount == Decimal("7500.00")
        assert prop.monthly_rent.currency == "QAR"


class TestPropertyRetrieval:
    def test_get_property_by_id(self, property_service, sample_property, admin_user):
        found = property_service.get_property(sample_property.id, admin_user)
        assert found.id == sample_property.id

    def test_get_nonexistent_raises(self, property_service, admin_user):
        with pytest.raises(PropertyNotFoundError):
            property_service.get_property(9999, admin_user)

    def test_owner_cannot_see_others_property(
        self, property_service, sample_property, owner_user, user_repo, password_hasher
    ):
        # Create another owner
        import os
        import tempfile

        from application.dto import UserRegisterDTO
        from application.services.auth_service import AuthService
        from domain.models.enums import UserRole
        from infrastructure.security import FileSessionStore
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".session")  # noqa: SIM115
        tmp.close()
        store = FileSessionStore(tmp.name)
        svc = AuthService(user_repo, password_hasher, store)
        other_owner = svc.register(UserRegisterDTO(
            username="otherowner2", email="other2@test.com", password="Test@1234",
            full_name="Other Owner 2", role=UserRole.OWNER, phone="+97444999002",
        ))
        os.unlink(tmp.name)
        with pytest.raises(AuthorizationError):
            property_service.get_property(sample_property.id, other_owner)


class TestPropertyUpdate:
    def test_update_name(self, property_service, sample_property, admin_user):
        dto = PropertyUpdateDTO(name="Updated Name")
        updated = property_service.update_property(sample_property.id, dto, admin_user)
        assert updated.name == "Updated Name"

    def test_update_status(self, property_service, sample_property, admin_user):
        dto = PropertyUpdateDTO(status=PropertyStatus.MAINTENANCE)
        updated = property_service.update_property(sample_property.id, dto, admin_user)
        assert updated.status == PropertyStatus.MAINTENANCE

    def test_update_rent(self, property_service, sample_property, admin_user):
        dto = PropertyUpdateDTO(monthly_rent=Decimal("8000"))
        updated = property_service.update_property(sample_property.id, dto, admin_user)
        assert updated.monthly_rent.amount == Decimal("8000.00")


class TestPropertyStatistics:
    def test_stats_returns_counts(self, property_service, sample_property, admin_user):
        stats = property_service.get_statistics(admin_user)
        assert stats["total"] >= 1
        assert "available" in stats
        assert "occupancy_rate" in stats

    def test_occupancy_rate_calculation(
        self, property_service, property_repo, admin_user, owner_user
    ):
        # Create a property and mark it occupied
        dto = make_property_dto(owner_user.id)
        prop = property_service.create_property(dto, admin_user)
        prop.mark_occupied()
        property_repo.save(prop)

        stats = property_service.get_statistics(admin_user)
        assert stats["occupied"] >= 1
        assert stats["occupancy_rate"] > 0
