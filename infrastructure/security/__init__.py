"""
infrastructure/security/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Security implementations: password hashing and session management.
تنفيذات الأمان: تشفير كلمة المرور وإدارة الجلسات.
"""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from pathlib import Path

from passlib.context import CryptContext

from domain.models.user import User
from infrastructure.config.settings import get_settings

logger = logging.getLogger(__name__)
_settings = get_settings()


# ---------------------------------------------------------------------------
# Password Hasher Interface & Implementation
# ---------------------------------------------------------------------------


class IPasswordHasher(ABC):
    """Abstract password hasher."""

    @abstractmethod
    def hash(self, password: str) -> str:
        ...

    @abstractmethod
    def verify(self, password: str, hashed: str) -> bool:
        ...


class BcryptPasswordHasher(IPasswordHasher):
    """
    Secure password hasher using passlib (pbkdf2_sha256).

    Uses pbkdf2_sha256 for broad compatibility, with no 72-byte limit.
    Production-grade password hashing with automatic salting.
    تشفير كلمات المرور باستخدام pbkdf2_sha256 مع salt تلقائية.
    """

    def __init__(self) -> None:
        self._ctx = CryptContext(schemes=["pbkdf2_sha256"], deprecated="auto")

    def hash(self, password: str) -> str:
        """Hash a plaintext password."""
        return self._ctx.hash(password)

    def verify(self, password: str, hashed: str) -> bool:
        """Verify a plaintext password against a hash."""
        try:
            return self._ctx.verify(password, hashed)
        except Exception:
            return False


# ---------------------------------------------------------------------------
# Session Store Interface & File-based Implementation
# ---------------------------------------------------------------------------


class ISessionStore(ABC):
    """Abstract session storage."""

    @abstractmethod
    def create(self, user: User) -> str:
        ...

    @abstractmethod
    def get_user_id(self, token: str) -> int | None:
        ...

    @abstractmethod
    def revoke(self, token: str) -> None:
        ...

    @abstractmethod
    def get_current(self) -> tuple[int, str] | None:
        """Return (user_id, token) for the current session."""
        ...


class FileSessionStore(ISessionStore):
    """
    File-based session store for CLI use.

    Stores session data in a local JSON file. Suitable for
    single-user CLI applications. Not suitable for web/multi-user.

    تخزين الجلسات في ملف JSON محلي. مناسب للتطبيقات CLI.
    """

    def __init__(self, session_file: str | None = None) -> None:
        self._path = Path(session_file or _settings.SESSION_FILE)

    def create(self, user: User) -> str:
        """Create a new session and persist it."""
        import secrets
        token = secrets.token_urlsafe(32)
        data = {
            "token": token,
            "user_id": user.id,
            "username": user.username,
            "role": user.role.value,
        }
        self._write(data)
        logger.debug("Session created for user %s", user.username)
        return token

    def get_user_id(self, token: str) -> int | None:
        """Return user_id if token matches current session."""
        data = self._read()
        if data and data.get("token") == token:
            return data.get("user_id")
        return None

    def revoke(self, token: str) -> None:
        """Revoke a session token."""
        data = self._read()
        if data and data.get("token") == token:
            self._path.unlink(missing_ok=True)
            logger.debug("Session revoked")

    def get_current(self) -> tuple[int, str] | None:
        """Return (user_id, token) for the active session, if any."""
        data = self._read()
        if data:
            uid = data.get("user_id")
            token = data.get("token")
            if uid and token:
                return (uid, token)
        return None

    def get_current_username(self) -> str | None:
        """Return username of the current session."""
        data = self._read()
        return data.get("username") if data else None

    def get_current_role(self) -> str | None:
        """Return role of the current session."""
        data = self._read()
        return data.get("role") if data else None

    def is_logged_in(self) -> bool:
        """Check if a session is currently active."""
        return self._read() is not None

    def _write(self, data: dict) -> None:
        try:
            self._path.write_text(json.dumps(data), encoding="utf-8")
        except OSError as e:
            logger.error("Failed to write session: %s", e)

    def _read(self) -> dict | None:
        try:
            if self._path.exists():
                return json.loads(self._path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            pass
        return None
