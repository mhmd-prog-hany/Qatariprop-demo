"""
infrastructure/database/repositories/user_repository.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
SQLAlchemy implementation of IUserRepository.
تنفيذ SQLAlchemy لواجهة IUserRepository.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from application.interfaces import IUserRepository
from domain.models.enums import UserRole, UserStatus
from domain.models.user import User
from infrastructure.database.models.user_model import UserORM

logger = logging.getLogger(__name__)


class SQLAlchemyUserRepository(IUserRepository):
    """SQLAlchemy-backed user repository."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, user_id: int) -> User | None:
        orm = self._session.get(UserORM, user_id)
        return self._to_domain(orm) if orm else None

    def get_by_username(self, username: str) -> User | None:
        stmt = select(UserORM).where(UserORM.username == username.lower())
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_by_email(self, email: str) -> User | None:
        stmt = select(UserORM).where(UserORM.email == email.lower())
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_all(self, role: str | None = None,
                active_only: bool = True) -> list[User]:
        stmt = select(UserORM)
        if role:
            stmt = stmt.where(UserORM.role == role)
        if active_only:
            stmt = stmt.where(UserORM.status == "active")
        stmt = stmt.order_by(UserORM.full_name)
        result = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in result]

    def count_all(self) -> int:
        """Return total number of registered users (all statuses)."""
        stmt = select(func.count(UserORM.id))
        return self._session.execute(stmt).scalar() or 0

    def save(self, user: User, password_hash: str) -> User:
        if user.id is None:
            # Create
            orm = UserORM(
                username=user.username,
                email=user.email,
                password_hash=password_hash,
                full_name=user.full_name,
                full_name_ar=user.full_name_ar,
                role=user.role.value,
                status=user.status.value,
                phone=user.phone,
                preferred_language=user.preferred_language,
            )
            self._session.add(orm)
            self._session.flush()
            return self._to_domain(orm)
        else:
            orm = self._session.get(UserORM, user.id)
            if orm:
                orm.full_name = user.full_name
                orm.full_name_ar = user.full_name_ar
                orm.email = user.email
                orm.role = user.role.value
                orm.status = user.status.value
                orm.phone = user.phone
                orm.preferred_language = user.preferred_language
                orm.password_hash = password_hash
                orm.last_login_at = user.last_login_at
                orm.updated_at = datetime.now(UTC).replace(tzinfo=None)
                self._session.flush()
            return self._to_domain(orm) if orm else user

    def delete(self, user_id: int) -> bool:
        orm = self._session.get(UserORM, user_id)
        if orm:
            orm.status = "inactive"
            self._session.flush()
            return True
        return False

    def get_password_hash(self, user_id: int) -> str | None:
        orm = self._session.get(UserORM, user_id)
        return orm.password_hash if orm else None

    def _to_domain(self, orm: UserORM) -> User:
        user = User(
            id=orm.id,
            username=orm.username,
            email=orm.email,
            full_name=orm.full_name,
            full_name_ar=orm.full_name_ar,
            role=UserRole(orm.role),
            status=UserStatus(orm.status),
            phone=orm.phone,
            preferred_language=orm.preferred_language,
            created_at=orm.created_at,
            updated_at=orm.updated_at,
            last_login_at=orm.last_login_at,
        )
        return user
