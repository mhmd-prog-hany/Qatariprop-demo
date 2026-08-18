"""
application/interfaces/repositories.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Abstract repository interfaces (Ports) for the application layer.
These define what the application needs without coupling to any ORM/DB.

واجهات المستودعات المجردة (المنافذ) للطبقة التطبيقية.
تحدد ما يحتاجه التطبيق دون الارتباط بأي ORM أو قاعدة بيانات.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import date

from domain.models.contract import Contract
from domain.models.maintenance import MaintenanceRequest
from domain.models.payment import Payment
from domain.models.property import Property
from domain.models.tenant import Tenant
from domain.models.user import User

# ---------------------------------------------------------------------------
# Base Repository
# ---------------------------------------------------------------------------


class BaseRepository(ABC):
    """
    Abstract base repository.
    All repositories extend this to ensure consistent interface.
    """

    @abstractmethod
    def get_by_id(self, entity_id: int) -> object | None:
        ...

    @abstractmethod
    def save(self, entity: object) -> object:
        ...

    @abstractmethod
    def delete(self, entity_id: int) -> bool:
        ...


# ---------------------------------------------------------------------------
# User Repository
# ---------------------------------------------------------------------------


class IUserRepository(ABC):
    """Abstract user repository interface."""

    @abstractmethod
    def get_by_id(self, user_id: int) -> User | None:
        """Fetch user by primary key."""
        ...

    @abstractmethod
    def get_by_username(self, username: str) -> User | None:
        """Fetch user by username."""
        ...

    @abstractmethod
    def get_by_email(self, email: str) -> User | None:
        """Fetch user by email address."""
        ...

    @abstractmethod
    def get_all(self, role: str | None = None,
                active_only: bool = True) -> list[User]:
        """List all users, optionally filtered by role."""
        ...

    @abstractmethod
    def save(self, user: User, password_hash: str) -> User:
        """Create or update a user record (with hashed password)."""
        ...

    @abstractmethod
    def delete(self, user_id: int) -> bool:
        """Soft-delete a user."""
        ...

    @abstractmethod
    def get_password_hash(self, user_id: int) -> str | None:
        """Retrieve stored password hash for verification."""
        ...


# ---------------------------------------------------------------------------
# Property Repository
# ---------------------------------------------------------------------------


class IPropertyRepository(ABC):
    """Abstract property repository interface."""

    @abstractmethod
    def get_by_id(self, property_id: int) -> Property | None:
        ...

    @abstractmethod
    def get_by_reference(self, reference_code: str) -> Property | None:
        ...

    @abstractmethod
    def get_all(
        self,
        owner_id: int | None = None,
        status: str | None = None,
        property_type: str | None = None,
        city: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Property], int]:
        """Returns (properties, total_count)."""
        ...

    @abstractmethod
    def save(self, property_: Property) -> Property:
        ...

    @abstractmethod
    def delete(self, property_id: int) -> bool:
        ...

    @abstractmethod
    def count_by_status(self, owner_id: int | None = None) -> dict[str, int]:
        """Return count of properties grouped by status."""
        ...

    @abstractmethod
    def get_next_reference_code(self) -> str:
        """Generate the next sequential reference code."""
        ...


# ---------------------------------------------------------------------------
# Tenant Repository
# ---------------------------------------------------------------------------


class ITenantRepository(ABC):
    """Abstract tenant repository interface."""

    @abstractmethod
    def get_by_id(self, tenant_id: int) -> Tenant | None:
        ...

    @abstractmethod
    def get_by_reference(self, reference_code: str) -> Tenant | None:
        ...

    @abstractmethod
    def get_by_national_id(self, national_id: str) -> Tenant | None:
        ...

    @abstractmethod
    def get_all(
        self,
        search: str | None = None,
        is_blacklisted: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Tenant], int]:
        """Returns (tenants, total_count)."""
        ...

    @abstractmethod
    def save(self, tenant: Tenant) -> Tenant:
        ...

    @abstractmethod
    def delete(self, tenant_id: int) -> bool:
        ...

    @abstractmethod
    def get_next_reference_code(self) -> str:
        ...


# ---------------------------------------------------------------------------
# Contract Repository
# ---------------------------------------------------------------------------


class IContractRepository(ABC):
    """Abstract contract repository interface."""

    @abstractmethod
    def get_by_id(self, contract_id: int) -> Contract | None:
        ...

    @abstractmethod
    def get_by_number(self, contract_number: str) -> Contract | None:
        ...

    @abstractmethod
    def get_all(
        self,
        property_id: int | None = None,
        tenant_id: int | None = None,
        owner_id: int | None = None,
        status: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Contract], int]:
        ...

    @abstractmethod
    def get_active_for_property(self, property_id: int) -> Contract | None:
        """Get the currently active contract for a property."""
        ...

    @abstractmethod
    def get_active_for_tenant(self, tenant_id: int) -> list[Contract]:
        """Get all active contracts for a tenant."""
        ...

    @abstractmethod
    def get_expiring_soon(self, days: int = 30) -> list[Contract]:
        """Get contracts expiring within `days` days."""
        ...

    @abstractmethod
    def save(self, contract: Contract) -> Contract:
        ...

    @abstractmethod
    def delete(self, contract_id: int) -> bool:
        ...

    @abstractmethod
    def get_next_contract_number(self) -> str:
        ...

    @abstractmethod
    def has_overlapping_contract(
        self, property_id: int, start_date: date, end_date: date,
        exclude_contract_id: int | None = None,
    ) -> bool:
        """Check for overlapping active contracts on a property."""
        ...


# ---------------------------------------------------------------------------
# Payment Repository
# ---------------------------------------------------------------------------


class IPaymentRepository(ABC):
    """Abstract payment repository interface."""

    @abstractmethod
    def get_by_id(self, payment_id: int) -> Payment | None:
        ...

    @abstractmethod
    def get_by_reference(self, reference_number: str) -> Payment | None:
        ...

    @abstractmethod
    def get_all(
        self,
        contract_id: int | None = None,
        tenant_id: int | None = None,
        property_id: int | None = None,
        status: str | None = None,
        payment_type: str | None = None,
        date_from: date | None = None,
        date_to: date | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Payment], int]:
        ...

    @abstractmethod
    def get_overdue(self, owner_id: int | None = None) -> list[Payment]:
        """Get all overdue payments."""
        ...

    @abstractmethod
    def get_pending_for_contract(self, contract_id: int) -> list[Payment]:
        """Get pending payments for a contract."""
        ...

    @abstractmethod
    def get_monthly_summary(
        self, year: int, month: int, owner_id: int | None = None
    ) -> dict[str, object]:
        """Aggregate payment stats for a month."""
        ...

    @abstractmethod
    def save(self, payment: Payment) -> Payment:
        ...

    @abstractmethod
    def delete(self, payment_id: int) -> bool:
        ...

    @abstractmethod
    def get_next_reference_number(self) -> str:
        ...


# ---------------------------------------------------------------------------
# Maintenance Repository
# ---------------------------------------------------------------------------


class IMaintenanceRepository(ABC):
    """Abstract maintenance request repository interface."""

    @abstractmethod
    def get_by_id(self, request_id: int) -> MaintenanceRequest | None:
        ...

    @abstractmethod
    def get_by_reference(self, reference_number: str) -> MaintenanceRequest | None:
        ...

    @abstractmethod
    def get_all(
        self,
        property_id: int | None = None,
        tenant_id: int | None = None,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[MaintenanceRequest], int]:
        ...

    @abstractmethod
    def get_open_by_property(self, property_id: int) -> list[MaintenanceRequest]:
        ...

    @abstractmethod
    def get_assigned_to_user(self, user_id: int) -> list[MaintenanceRequest]:
        ...

    @abstractmethod
    def save(self, request: MaintenanceRequest) -> MaintenanceRequest:
        ...

    @abstractmethod
    def delete(self, request_id: int) -> bool:
        ...

    @abstractmethod
    def get_next_reference_number(self) -> str:
        ...

    @abstractmethod
    def count_by_status(
        self, property_id: int | None = None
    ) -> dict[str, int]:
        ...
