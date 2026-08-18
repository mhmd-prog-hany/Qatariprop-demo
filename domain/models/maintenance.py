"""
domain/models/maintenance.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Maintenance request and work order domain entities.
نماذج طلبات الصيانة وأوامر العمل.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime

from domain.exceptions import MaintenanceRequestAlreadyClosedError
from domain.models.enums import (
    MaintenanceCategory,
    MaintenancePriority,
    MaintenanceStatus,
)
from domain.value_objects.money import Money


@dataclass
class MaintenanceUpdate:
    """A status update / comment on a maintenance request."""
    status: MaintenanceStatus
    message: str
    message_ar: str = ""
    updated_by_user_id: int | None = None
    updated_by_name: str = ""
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    media_paths: list[str] = field(default_factory=list)


@dataclass
class MaintenanceRequest:
    """
    Maintenance request domain entity.

    Represents a maintenance issue reported by a tenant or staff member.
    Tracks the full lifecycle from submission to resolution.

    نموذج طلب الصيانة. يمثل مشكلة صيانة أبلغ عنها مستأجر أو موظف.
    يتتبع دورة الحياة الكاملة من الإبلاغ حتى الحل.

    Attributes:
        id: Auto-assigned database ID.
        reference_number: Human-readable ref (e.g. "MNT-2024-0001").
        property_id: FK to Property.
        tenant_id: FK to Tenant (reporter). Optional if reported by staff.
        contract_id: FK to active Contract.
        category: Plumbing, Electrical, HVAC, etc.
        priority: Low / Medium / High / Urgent / Emergency.
        status: Open → Assigned → In Progress → Completed → Closed.
        title: Short description.
        title_ar: Short description in Arabic.
        description: Full description of the issue.
        description_ar: Full description in Arabic.
        location_in_unit: Specific location (e.g. "Master bathroom").
        preferred_schedule: Tenant's preferred time for work.
        assigned_to_user_id: Technician/staff assigned.
        assigned_to_name: Name of assigned person.
        estimated_cost: Expected cost of repair.
        actual_cost: Actual cost incurred.
        is_billable_to_tenant: Whether cost is charged to tenant.
        scheduled_date: Planned date for work.
        completed_date: Actual completion date.
        media_paths: Photos/videos of the issue.
        updates: History of status updates.
        notes: Internal notes.
        tenant_rating: Tenant's satisfaction rating (1-5).
        tenant_feedback: Tenant's feedback after resolution.
        created_at / updated_at: Timestamps.
    """

    id: int | None
    reference_number: str
    property_id: int
    category: MaintenanceCategory
    priority: MaintenancePriority
    title: str

    tenant_id: int | None = None
    contract_id: int | None = None
    title_ar: str = ""
    description: str = ""
    description_ar: str = ""
    location_in_unit: str = ""
    preferred_schedule: str = ""

    status: MaintenanceStatus = MaintenanceStatus.OPEN

    assigned_to_user_id: int | None = None
    assigned_to_name: str = ""
    assigned_at: datetime | None = None

    estimated_cost: Money | None = None
    actual_cost: Money | None = None
    is_billable_to_tenant: bool = False

    scheduled_date: date | None = None
    completed_date: date | None = None

    media_paths: list[str] = field(default_factory=list)
    updates: list[MaintenanceUpdate] = field(default_factory=list)
    notes: str = ""

    # Feedback
    tenant_rating: int | None = None    # 1-5
    tenant_feedback: str = ""
    feedback_at: datetime | None = None

    created_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))

    def __post_init__(self) -> None:
        if not self.title.strip():
            raise ValueError("Maintenance request title is required")
        if self.tenant_rating is not None and not (1 <= self.tenant_rating <= 5):
            raise ValueError("Rating must be between 1 and 5")

    # ------------------------------------------------------------------
    # Computed properties
    # ------------------------------------------------------------------

    @property
    def is_open(self) -> bool:
        return self.status in (MaintenanceStatus.OPEN, MaintenanceStatus.ASSIGNED,
                               MaintenanceStatus.IN_PROGRESS, MaintenanceStatus.PENDING_PARTS)

    @property
    def is_closed(self) -> bool:
        return self.status in (MaintenanceStatus.CLOSED, MaintenanceStatus.CANCELLED)

    @property
    def days_open(self) -> int:
        """Number of days since request was opened."""
        if self.completed_date:
            return (self.completed_date - self.created_at.date()).days
        return (datetime.now(UTC).replace(tzinfo=None).date() - self.created_at.date()).days

    @property
    def resolution_time_days(self) -> int | None:
        """Days from creation to completion (None if not completed)."""
        if not self.completed_date:
            return None
        return (self.completed_date - self.created_at.date()).days

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------

    def _guard_not_closed(self) -> None:
        if self.is_closed:
            raise MaintenanceRequestAlreadyClosedError(self.id or 0)

    def assign(self, user_id: int, user_name: str,
               scheduled_date: date | None = None) -> None:
        """Assign the request to a technician."""
        self._guard_not_closed()
        self.assigned_to_user_id = user_id
        self.assigned_to_name = user_name
        self.assigned_at = datetime.now(UTC).replace(tzinfo=None)
        self.scheduled_date = scheduled_date
        self.status = MaintenanceStatus.ASSIGNED
        self._add_update(
            MaintenanceStatus.ASSIGNED,
            f"Assigned to {user_name}",
            updated_by_user_id=user_id,
            updated_by_name=user_name,
        )
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def start_work(self) -> None:
        """Mark work as started (In Progress)."""
        self._guard_not_closed()
        self.status = MaintenanceStatus.IN_PROGRESS
        self._add_update(MaintenanceStatus.IN_PROGRESS, "Work started")
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def mark_pending_parts(self, notes: str = "") -> None:
        """Mark as waiting for parts/materials."""
        self._guard_not_closed()
        self.status = MaintenanceStatus.PENDING_PARTS
        self._add_update(MaintenanceStatus.PENDING_PARTS,
                         notes or "Waiting for parts/materials")
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def complete(self, actual_cost: Money | None = None,
                 notes: str = "") -> None:
        """Mark work as completed."""
        self._guard_not_closed()
        self.status = MaintenanceStatus.COMPLETED
        self.completed_date = date.today()
        if actual_cost:
            self.actual_cost = actual_cost
        self._add_update(MaintenanceStatus.COMPLETED,
                         notes or "Work completed successfully")
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def close(self, notes: str = "") -> None:
        """Close the request (after tenant confirmation)."""
        self.status = MaintenanceStatus.CLOSED
        self._add_update(MaintenanceStatus.CLOSED,
                         notes or "Request closed")
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def cancel(self, notes: str = "") -> None:
        """Cancel the request."""
        self._guard_not_closed()
        self.status = MaintenanceStatus.CANCELLED
        self._add_update(MaintenanceStatus.CANCELLED,
                         notes or "Request cancelled")
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def add_feedback(self, rating: int, feedback: str = "") -> None:
        """Record tenant feedback after completion."""
        if not (1 <= rating <= 5):
            raise ValueError("Rating must be 1-5")
        self.tenant_rating = rating
        self.tenant_feedback = feedback
        self.feedback_at = datetime.now(UTC).replace(tzinfo=None)
        self.updated_at = datetime.now(UTC).replace(tzinfo=None)

    def _add_update(self, status: MaintenanceStatus, message: str,
                    updated_by_user_id: int | None = None,
                    updated_by_name: str = "") -> None:
        self.updates.append(
            MaintenanceUpdate(
                status=status,
                message=message,
                updated_by_user_id=updated_by_user_id,
                updated_by_name=updated_by_name,
            )
        )

    def __repr__(self) -> str:
        return (
            f"MaintenanceRequest(id={self.id}, ref={self.reference_number!r}, "
            f"property_id={self.property_id}, status={self.status.value}, "
            f"priority={self.priority.value})"
        )
