"""
domain/models/user.py
~~~~~~~~~~~~~~~~~~~~~~
User domain entity with RBAC support.
نموذج المستخدم مع دعم صلاحيات RBAC.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime

from domain.models.enums import UserRole, UserStatus


@dataclass
class User:
    """
    Core user entity.

    Represents any system user: Admin, Property Owner, or Tenant.
    Authentication and authorization are handled at the infrastructure layer;
    the domain only knows about roles and identity.

    نموذج المستخدم الأساسي. يمثل أي مستخدم: مدير، مالك، أو مستأجر.
    """

    id: int | None
    username: str
    email: str
    full_name: str
    full_name_ar: str
    role: UserRole
    status: UserStatus = UserStatus.ACTIVE
    phone: str = ""
    national_id: str = ""
    nationality: str = ""
    profile_photo: str = ""
    preferred_language: str = "ar"
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    last_login_at: datetime | None = None

    # Stored as hashed value - never plaintext
    _password_hash: str = field(default="", repr=False)

    def __post_init__(self) -> None:
        self.username = self.username.strip().lower()
        self.email = self.email.strip().lower()

    # ------------------------------------------------------------------
    # Identity helpers
    # ------------------------------------------------------------------

    @property
    def display_name(self) -> str:
        """Preferred display name based on language."""
        if self.preferred_language == "ar" and self.full_name_ar:
            return self.full_name_ar
        return self.full_name

    @property
    def is_admin(self) -> bool:
        return self.role == UserRole.ADMIN

    @property
    def is_owner(self) -> bool:
        return self.role == UserRole.OWNER

    @property
    def is_tenant(self) -> bool:
        return self.role == UserRole.TENANT

    @property
    def is_active(self) -> bool:
        return self.status == UserStatus.ACTIVE

    def has_permission(self, required_role: UserRole) -> bool:
        """
        Check if the user has at minimum the required role.

        Role hierarchy: ADMIN > OWNER > STAFF > TENANT
        """
        hierarchy = {
            UserRole.ADMIN: 4,
            UserRole.OWNER: 3,
            UserRole.STAFF: 2,
            UserRole.TENANT: 1,
        }
        return hierarchy.get(self.role, 0) >= hierarchy.get(required_role, 0)

    def can_manage_property(self, owner_id: int) -> bool:
        """Check if user can manage a specific property."""
        if self.is_admin:
            return True
        return bool(self.is_owner and self.id == owner_id)

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def activate(self) -> None:
        """Activate user account."""
        self.status = UserStatus.ACTIVE
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def deactivate(self) -> None:
        """Deactivate user account."""
        self.status = UserStatus.INACTIVE
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def suspend(self) -> None:
        """Suspend user account."""
        self.status = UserStatus.SUSPENDED
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def record_login(self) -> None:
        """Update last login timestamp."""
        self.last_login_at = datetime.now(UTC).replace(tzinfo=None)
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def __repr__(self) -> str:
        return (
            f"User(id={self.id}, username={self.username!r}, "
            f"role={self.role.value}, status={self.status.value})"
        )
