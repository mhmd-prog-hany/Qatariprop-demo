"""
infrastructure/database/models/portal_session_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Portal session tokens for Owner and Tenant portals.

Separate from the main admin session — portals use token-based
sessions scoped to their role with explicit expiry.

نموذج جلسات البوابة للمالكين والمستأجرين.
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.database.base import Base


class PortalSessionORM(Base):
    """
    Token-based session for portal users (owners and tenants).

    Each portal login creates a session record. Sessions expire
    after PORTAL_SESSION_EXPIRE_HOURS hours of inactivity.
    """
    __tablename__ = "portal_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=False, index=True
    )
    token: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    portal_type: Mapped[str] = mapped_column(String(20), nullable=False)  # "owner" | "tenant"
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    ip_address: Mapped[str] = mapped_column(String(50), default="")
    user_agent: Mapped[str] = mapped_column(String(500), default="")
    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    last_activity_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None)
    )

    def is_expired(self) -> bool:
        return datetime.now(UTC).replace(tzinfo=None) > self.expires_at

    def __repr__(self) -> str:
        return f"<PortalSession id={self.id} portal={self.portal_type!r} user_id={self.user_id}>"
