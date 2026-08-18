"""
domain/events/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~
Domain events for QatariProp.
الأحداث المجالية — يتم إطلاقها عند تغيير حالة الكيانات.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime


@dataclass
class DomainEvent:
    """Base domain event."""
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    event_id: str = field(default_factory=lambda: __import__("uuid").uuid4().hex)

    @property
    def event_type(self) -> str:
        return self.__class__.__name__


# ---------------------------------------------------------------------------
# Property Events
# ---------------------------------------------------------------------------


@dataclass
class PropertyCreated(DomainEvent):
    property_id: int = 0
    owner_id: int = 0
    property_name: str = ""
    reference_code: str = ""


@dataclass
class PropertyStatusChanged(DomainEvent):
    property_id: int = 0
    old_status: str = ""
    new_status: str = ""


# ---------------------------------------------------------------------------
# Contract Events
# ---------------------------------------------------------------------------


@dataclass
class ContractCreated(DomainEvent):
    contract_id: int = 0
    contract_number: str = ""
    property_id: int = 0
    tenant_id: int = 0
    owner_id: int = 0


@dataclass
class ContractActivated(DomainEvent):
    contract_id: int = 0
    contract_number: str = ""
    property_id: int = 0
    tenant_id: int = 0


@dataclass
class ContractTerminated(DomainEvent):
    contract_id: int = 0
    contract_number: str = ""
    property_id: int = 0
    tenant_id: int = 0
    reason: str = ""


@dataclass
class ContractExpiringSoon(DomainEvent):
    contract_id: int = 0
    contract_number: str = ""
    tenant_id: int = 0
    days_remaining: int = 0


@dataclass
class ContractRenewed(DomainEvent):
    old_contract_id: int = 0
    new_contract_id: int = 0
    tenant_id: int = 0
    property_id: int = 0


# ---------------------------------------------------------------------------
# Payment Events
# ---------------------------------------------------------------------------


@dataclass
class PaymentReceived(DomainEvent):
    payment_id: int = 0
    reference_number: str = ""
    tenant_id: int = 0
    contract_id: int = 0
    amount: str = ""
    currency: str = "QAR"


@dataclass
class PaymentOverdue(DomainEvent):
    payment_id: int = 0
    reference_number: str = ""
    tenant_id: int = 0
    days_overdue: int = 0
    amount_due: str = ""


@dataclass
class LateFeeApplied(DomainEvent):
    payment_id: int = 0
    tenant_id: int = 0
    late_fee_amount: str = ""
    percentage: float = 0.0


# ---------------------------------------------------------------------------
# Maintenance Events
# ---------------------------------------------------------------------------


@dataclass
class MaintenanceRequestCreated(DomainEvent):
    request_id: int = 0
    reference_number: str = ""
    property_id: int = 0
    tenant_id: int | None = None
    priority: str = ""
    category: str = ""


@dataclass
class MaintenanceRequestAssigned(DomainEvent):
    request_id: int = 0
    assigned_to_user_id: int = 0
    assigned_to_name: str = ""


@dataclass
class MaintenanceRequestCompleted(DomainEvent):
    request_id: int = 0
    reference_number: str = ""
    tenant_id: int | None = None
    actual_cost: str | None = None


# ---------------------------------------------------------------------------
# Tenant Events
# ---------------------------------------------------------------------------


@dataclass
class TenantRegistered(DomainEvent):
    tenant_id: int = 0
    reference_code: str = ""
    full_name: str = ""


@dataclass
class TenantBlacklisted(DomainEvent):
    tenant_id: int = 0
    reason: str = ""


# ---------------------------------------------------------------------------
# User Events
# ---------------------------------------------------------------------------


@dataclass
class UserLoggedIn(DomainEvent):
    user_id: int = 0
    username: str = ""
    role: str = ""


__all__ = [
    "ContractActivated",
    "ContractCreated",
    "ContractExpiringSoon",
    "ContractRenewed",
    "ContractTerminated",
    "DomainEvent",
    "LateFeeApplied",
    "MaintenanceRequestAssigned",
    "MaintenanceRequestCompleted",
    "MaintenanceRequestCreated",
    "PaymentOverdue",
    "PaymentReceived",
    "PropertyCreated",
    "PropertyStatusChanged",
    "TenantBlacklisted",
    "TenantRegistered",
    "UserLoggedIn",
]
