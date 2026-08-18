"""
application/services/auth_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Authentication and session management service.
خدمة المصادقة وإدارة الجلسات.
"""

from __future__ import annotations

import logging

from application.dto import UserRegisterDTO, UserResponseDTO
from application.interfaces import IUserRepository
from domain.exceptions import (
    AuthenticationError,
    InvalidCredentialsError,
    UserAlreadyExistsError,
    UserNotFoundError,
)
from domain.models.enums import UserStatus
from domain.models.user import User
from infrastructure.security import IPasswordHasher, ISessionStore

logger = logging.getLogger(__name__)


class AuthService:
    """
    Authentication and authorization service.

    Handles user registration, login, session management, and
    password operations. Delegates security primitives to the
    infrastructure security module.

    خدمة المصادقة والتفويض. تتعامل مع تسجيل المستخدمين وتسجيل
    الدخول وإدارة الجلسات وعمليات كلمة المرور.
    """

    def __init__(
        self,
        user_repository: IUserRepository,
        password_hasher: IPasswordHasher,
        session_store: ISessionStore,
    ) -> None:
        self._repo = user_repository
        self._hasher = password_hasher
        self._session = session_store

    # ------------------------------------------------------------------
    # Registration
    # ------------------------------------------------------------------

    def register(self, dto: UserRegisterDTO) -> User:
        """
        Register a new user.

        Args:
            dto: Registration data.

        Returns:
            The newly created User entity.

        Raises:
            UserAlreadyExistsError: If username or email is taken.
        """
        # Check uniqueness
        if self._repo.get_by_username(dto.username):
            raise UserAlreadyExistsError(dto.username)
        if dto.email and self._repo.get_by_email(dto.email):
            raise UserAlreadyExistsError(dto.email)

        password_hash = self._hasher.hash(dto.password)

        user = User(
            id=None,
            username=dto.username,
            email=dto.email,
            full_name=dto.full_name,
            full_name_ar=dto.full_name_ar,
            role=dto.role,
            status=UserStatus.ACTIVE,
            phone=dto.phone,
            preferred_language=dto.preferred_language,
        )

        saved_user = self._repo.save(user, password_hash)
        logger.info("User registered: %s (role=%s)", saved_user.username, saved_user.role.value)
        return saved_user

    # ------------------------------------------------------------------
    # Login / Logout
    # ------------------------------------------------------------------

    def login(self, username: str, password: str) -> tuple[User, str]:
        """
        Authenticate a user and create a session.

        Args:
            username: Username or email.
            password: Plaintext password.

        Returns:
            Tuple of (User, session_token).

        Raises:
            InvalidCredentialsError: If credentials are wrong.
            AuthenticationError: If account is not active.
        """
        # Support login by email or username
        user = self._repo.get_by_username(username)
        if not user:
            user = self._repo.get_by_email(username)
        if not user:
            raise InvalidCredentialsError()

        # Verify password
        stored_hash = self._repo.get_password_hash(user.id)  # type: ignore[arg-type]
        if not stored_hash or not self._hasher.verify(password, stored_hash):
            raise InvalidCredentialsError()

        # Check account status
        if not user.is_active:
            raise AuthenticationError(
                f"Account is {user.status.value}. Please contact admin."
            )

        # Record login
        user.record_login()
        self._repo.save(user, stored_hash)

        # Create session
        token = self._session.create(user)
        logger.info("User logged in: %s", user.username)

        return user, token

    def logout(self, token: str) -> None:
        """
        Invalidate a session token.

        Args:
            token: The session token to revoke.
        """
        self._session.revoke(token)
        logger.info("Session revoked")

    def get_current_user(self, token: str) -> User | None:
        """
        Get the currently authenticated user from a session token.

        Args:
            token: Session token.

        Returns:
            User entity if session is valid, None otherwise.
        """
        user_id = self._session.get_user_id(token)
        if not user_id:
            return None
        return self._repo.get_by_id(user_id)

    # ------------------------------------------------------------------
    # Password management
    # ------------------------------------------------------------------

    def change_password(
        self, user_id: int, current_password: str, new_password: str
    ) -> None:
        """
        Change a user's password.

        Args:
            user_id: The user's ID.
            current_password: Current password for verification.
            new_password: New password to set.

        Raises:
            InvalidCredentialsError: If current password is wrong.
            UserNotFoundError: If user doesn't exist.
        """
        user = self._repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(str(user_id))

        stored_hash = self._repo.get_password_hash(user_id)
        if not stored_hash or not self._hasher.verify(current_password, stored_hash):
            raise InvalidCredentialsError()

        new_hash = self._hasher.hash(new_password)
        self._repo.save(user, new_hash)
        logger.info("Password changed for user: %s", user.username)

    def admin_reset_password(self, admin_user: User, target_user_id: int,
                              new_password: str) -> None:
        """Admin-only password reset without knowing current password."""
        if not admin_user.is_admin:
            raise AuthenticationError("Only admins can reset passwords")

        target_user = self._repo.get_by_id(target_user_id)
        if not target_user:
            raise UserNotFoundError(str(target_user_id))

        new_hash = self._hasher.hash(new_password)
        self._repo.save(target_user, new_hash)
        logger.info("Admin %s reset password for user %s",
                    admin_user.username, target_user.username)

    # ------------------------------------------------------------------
    # User management
    # ------------------------------------------------------------------

    def get_user(self, user_id: int) -> User:
        """Fetch a user by ID, raising if not found."""
        user = self._repo.get_by_id(user_id)
        if not user:
            raise UserNotFoundError(str(user_id))
        return user

    def list_users(self, role: str | None = None,
                   active_only: bool = True) -> list[User]:
        """List users with optional filters."""
        return self._repo.get_all(role=role, active_only=active_only)

    def to_response_dto(self, user: User) -> UserResponseDTO:
        """Convert User entity to response DTO."""
        return UserResponseDTO(
            id=user.id,  # type: ignore[arg-type]
            username=user.username,
            email=user.email,
            full_name=user.full_name,
            full_name_ar=user.full_name_ar,
            role=user.role,
            phone=user.phone,
            preferred_language=user.preferred_language,
            created_at=user.created_at,
        )
