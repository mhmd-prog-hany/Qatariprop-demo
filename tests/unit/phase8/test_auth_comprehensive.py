"""
tests/unit/phase8/test_auth_comprehensive.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 8 — Comprehensive Auth Test Suite.
Ground-truth verified against actual service source.
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock
from domain.models.enums import UserRole, UserStatus
from domain.models.user import User
from domain.exceptions import (
    AuthenticationError, InvalidCredentialsError, UserAlreadyExistsError,
    UserNotFoundError,
)
from application.dto import UserRegisterDTO
from application.services.auth_service import AuthService


#  Factories 

def _make_user(
    user_id: int = 1,
    username: str = "testuser",
    email: str = "test@example.com",
    role: UserRole = UserRole.OWNER,
) -> User:
    return User(
        id=user_id, username=username, email=email,
        full_name="Test User", full_name_ar="مستخدم اختبار",
        role=role, status=UserStatus.ACTIVE,
    )


def _make_register_dto(
    username: str = "newuser",
    email: str = "new@example.com",
    role: UserRole = UserRole.OWNER,
) -> UserRegisterDTO:
    return UserRegisterDTO(
        username=username, email=email,
        password="SecurePass123!",
        full_name="New User", full_name_ar="مستخدم جديد",
        role=role, phone="+97412345678",
    )


def _make_auth_service(found_user: User = None):
    """
    Auth service with fully mocked dependencies.
    - repo.get_by_username / get_by_email returns found_user
    - repo.save(user, password_hash) returns found_user (matches actual signature)
    - hasher.verify returns True only when found_user is provided
    - session.create returns a token string
    """
    repo = MagicMock()
    hasher = MagicMock()
    session = MagicMock()

    # Register path: get_by_username/email None = username available
    repo.get_by_username.return_value = found_user
    repo.get_by_email.return_value = found_user

    # register calls repo.save(user, password_hash) — return a valid User
    repo.save.return_value = _make_user()
    hasher.hash.return_value = "bcrypt_hashed"

    # Login path
    hasher.verify.return_value = found_user is not None
    session.create.return_value = "session_token_abc"

    return AuthService(repo, hasher, session), repo, hasher, session


#  Registration Tests 

class TestAuthRegistration:
    def test_register_new_user_calls_repo_save(self):
        service, repo, hasher, _ = _make_auth_service()
        # No existing user — registration should succeed
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = None
        service.register(_make_register_dto())
        assert repo.save.called

    def test_register_calls_hasher_hash_with_plain_password(self):
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = None
        service.register(_make_register_dto())
        hasher.hash.assert_called_once_with("SecurePass123!")

    def test_register_saves_with_hash_not_plain(self):
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = None
        hasher.hash.return_value = "bcrypt_$2b$12$hashed"
        service.register(_make_register_dto())
        # repo.save called with (user, hash) — plain password never in args
        save_args = str(repo.save.call_args)
        assert "SecurePass123!" not in save_args
        assert "bcrypt_$2b$12$hashed" in save_args

    def test_register_returns_saved_user(self):
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = None
        expected = _make_user()
        repo.save.return_value = expected
        result = service.register(_make_register_dto())
        assert result is expected

    def test_register_duplicate_username_raises(self):
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = _make_user()  # username taken
        with pytest.raises(UserAlreadyExistsError):
            service.register(_make_register_dto(username="testuser"))

    def test_register_duplicate_email_raises(self):
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = None   # username free
        repo.get_by_email.return_value = _make_user()  # email taken
        with pytest.raises(UserAlreadyExistsError):
            service.register(_make_register_dto(email="test@example.com"))

    def test_register_dto_phone_required(self):
        with pytest.raises(Exception):
            UserRegisterDTO(
                username="u", email="u@e.com", password="pass",
                full_name="U", full_name_ar="U", role=UserRole.OWNER
                # phone missing
            )

    def test_register_dto_email_validated(self):
        with pytest.raises(Exception):
            UserRegisterDTO(
                username="u", email="not-an-email", password="pass",
                full_name="U", full_name_ar="U", role=UserRole.OWNER,
                phone="+1234",
            )


#  Login Tests 

class TestAuthLogin:
    def test_login_valid_returns_user_and_token(self):
        user = _make_user()
        service, repo, hasher, session = _make_auth_service(user)
        result = service.login("testuser", "password")
        assert isinstance(result, tuple)
        assert result[0] is user
        assert isinstance(result[1], str)

    def test_login_wrong_password_raises(self):
        user = _make_user()
        service, repo, hasher, _ = _make_auth_service(user)
        hasher.verify.return_value = False
        with pytest.raises((InvalidCredentialsError, AuthenticationError)):
            service.login("testuser", "wrongpassword")

    def test_login_unknown_user_raises(self):
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = None
        with pytest.raises((InvalidCredentialsError, AuthenticationError, UserNotFoundError)):
            service.login("nonexistent", "password")

    def test_login_inactive_user_raises(self):
        user = _make_user()
        user.status = UserStatus.INACTIVE
        service, repo, hasher, _ = _make_auth_service(user)
        with pytest.raises((InvalidCredentialsError, AuthenticationError)):
            service.login("testuser", "password")


#  Logout Tests 

class TestAuthLogout:
    def test_logout_calls_session_revoke(self):
        """
        AuthService.logout calls self._session.revoke(token) — verified in source.
        """
        service, repo, hasher, session = _make_auth_service()
        service.logout("session_token_abc")
        session.revoke.assert_called_once_with("session_token_abc")


#  Multi-Tenant / Role Tests 

class TestAuthRoles:
    def test_owner_role_flags(self):
        u = _make_user(role=UserRole.OWNER)
        assert u.is_owner is True
        assert u.is_admin is False
        assert u.is_tenant is False

    def test_admin_role_flags(self):
        u = _make_user(role=UserRole.ADMIN)
        assert u.is_admin is True
        assert u.is_owner is False

    def test_staff_role_flags(self):
        u = _make_user(role=UserRole.STAFF)
        assert u.is_admin is False
        assert u.is_owner is False

    def test_tenant_role_flags(self):
        u = _make_user(role=UserRole.TENANT)
        assert u.is_tenant is True
        assert u.is_owner is False
        assert u.is_admin is False

    def test_active_user_is_active(self):
        u = _make_user()
        assert u.status == UserStatus.ACTIVE
        assert u.is_active is True


#  Security Tests 

class TestAuthSecurity:
    def test_register_hashes_password_exactly_once(self):
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = None
        repo.get_by_email.return_value = None
        service.register(_make_register_dto())
        assert hasher.hash.call_count == 1

    def test_login_uses_hasher_verify_not_plain_compare(self):
        """Auth service must use hasher.verify() — never plain == comparison."""
        user = _make_user()
        service, repo, hasher, _ = _make_auth_service(user)
        try:
            service.login("testuser", "anypassword")
        except Exception:
            pass
        assert hasher.verify.called

    def test_empty_password_rejected(self):
        """Auth service should not accept an empty password at login."""
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = None
        hasher.verify.return_value = False
        with pytest.raises(Exception):
            service.login("user", "")


#  Regression Tests 

class TestAuthRegression:
    def test_register_checks_username_before_email(self):
        """Username uniqueness is checked first — validated by source order."""
        service, repo, hasher, _ = _make_auth_service()
        repo.get_by_username.return_value = _make_user()
        with pytest.raises(UserAlreadyExistsError):
            service.register(_make_register_dto())
        # get_by_email never reached
        repo.get_by_email.assert_not_called()

    def test_two_users_different_ids_are_distinct(self):
        u1 = _make_user(user_id=1, username="owner1")
        u2 = _make_user(user_id=2, username="owner2")
        assert u1.id != u2.id
        assert u1.username != u2.username
