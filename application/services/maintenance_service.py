"""
application/services/maintenance_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Maintenance request management service.
خدمة إدارة طلبات الصيانة.
"""

from __future__ import annotations

import logging

from application.dto import (
    MaintenanceAssignDTO,
    MaintenanceCreateDTO,
    MaintenanceResponseDTO,
    MaintenanceUpdateDTO,
)
from application.interfaces import IMaintenanceRepository
from domain.exceptions import AuthorizationError, MaintenanceRequestNotFoundError
from domain.models.enums import MaintenanceStatus
from domain.models.maintenance import MaintenanceRequest
from domain.models.user import User
from domain.value_objects.money import Money

logger = logging.getLogger(__name__)


class MaintenanceService:
    """Maintenance request lifecycle management service."""

    def __init__(self, maintenance_repository: IMaintenanceRepository) -> None:
        self._repo = maintenance_repository

    def create_request(
        self, dto: MaintenanceCreateDTO, current_user: User
    ) -> MaintenanceRequest:
        """Create a new maintenance request."""
        reference = self._repo.get_next_reference_number()

        estimated_cost = None
        if dto.estimated_cost is not None:
            estimated_cost = Money.of(dto.estimated_cost, dto.currency)

        request = MaintenanceRequest(
            id=None,
            reference_number=reference,
            property_id=dto.property_id,
            category=dto.category,
            priority=dto.priority,
            title=dto.title,
            title_ar=dto.title_ar,
            description=dto.description,
            description_ar=dto.description_ar,
            location_in_unit=dto.location_in_unit,
            preferred_schedule=dto.preferred_schedule,
            tenant_id=dto.tenant_id,
            contract_id=dto.contract_id,
            estimated_cost=estimated_cost,
            is_billable_to_tenant=dto.is_billable_to_tenant,
        )

        saved = self._repo.save(request)
        logger.info("Maintenance request created: %s (property=%d, priority=%s)",
                    saved.reference_number, saved.property_id, saved.priority.value)
        return saved

    def assign_request(
        self, request_id: int, dto: MaintenanceAssignDTO, current_user: User
    ) -> MaintenanceRequest:
        """Assign request to a technician."""
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Permission denied")
        request = self._get_request(request_id)
        request.assign(dto.assigned_to_user_id, dto.assigned_to_name, dto.scheduled_date)
        return self._repo.save(request)

    def update_status(
        self, request_id: int, dto: MaintenanceUpdateDTO, current_user: User
    ) -> MaintenanceRequest:
        """Update the status of a maintenance request."""
        request = self._get_request(request_id)

        if dto.status == MaintenanceStatus.IN_PROGRESS:
            request.start_work()
        elif dto.status == MaintenanceStatus.PENDING_PARTS:
            request.mark_pending_parts(dto.message)
        elif dto.status == MaintenanceStatus.COMPLETED:
            actual_cost = None
            if dto.actual_cost is not None:
                actual_cost = Money.of(dto.actual_cost, "QAR")
            request.complete(actual_cost=actual_cost, notes=dto.message)
        elif dto.status == MaintenanceStatus.CLOSED:
            request.close(dto.message)
        elif dto.status == MaintenanceStatus.CANCELLED:
            request.cancel(dto.message)

        if dto.scheduled_date:
            request.scheduled_date = dto.scheduled_date

        return self._repo.save(request)

    def close_request(self, request_id: int, current_user: User) -> MaintenanceRequest:
        """Close a completed request."""
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Permission denied")
        request = self._get_request(request_id)
        request.close()
        return self._repo.save(request)

    def add_feedback(
        self, request_id: int, rating: int, feedback: str, current_user: User
    ) -> MaintenanceRequest:
        """Record tenant feedback on a completed request."""
        request = self._get_request(request_id)
        if current_user.is_tenant and request.tenant_id != current_user.id:
            raise AuthorizationError("Access denied")
        request.add_feedback(rating, feedback)
        return self._repo.save(request)

    def get_request(self, request_id: int, current_user: User) -> MaintenanceRequest:
        """Get request by ID."""
        request = self._get_request(request_id)
        if current_user.is_tenant and request.tenant_id != current_user.id:
            raise AuthorizationError("Access denied")
        return request

    def list_requests(
        self,
        current_user: User,
        property_id: int | None = None,
        status: str | None = None,
        priority: str | None = None,
        category: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[MaintenanceRequest], int]:
        """List maintenance requests with filters."""
        tenant_id = current_user.id if current_user.is_tenant else None
        return self._repo.get_all(
            property_id=property_id,
            tenant_id=tenant_id,
            status=status,
            priority=priority,
            category=category,
            page=page,
            page_size=page_size,
        )

    def get_statistics(self) -> dict[str, object]:
        """Get maintenance statistics."""
        counts = self._repo.count_by_status()
        total = sum(counts.values())
        return {"total": total, "counts_by_status": counts}

    def _get_request(self, request_id: int) -> MaintenanceRequest:
        request = self._repo.get_by_id(request_id)
        if not request:
            raise MaintenanceRequestNotFoundError(request_id)
        return request

    def to_response_dto(self, request: MaintenanceRequest) -> MaintenanceResponseDTO:
        """Convert MaintenanceRequest to response DTO."""
        return MaintenanceResponseDTO(
            id=request.id,  # type: ignore[arg-type]
            reference_number=request.reference_number,
            property_id=request.property_id,
            tenant_id=request.tenant_id,
            category=request.category,
            priority=request.priority,
            status=request.status,
            title=request.title,
            title_ar=request.title_ar,
            assigned_to_name=request.assigned_to_name,
            days_open=request.days_open,
            estimated_cost_amount=(
                request.estimated_cost.amount if request.estimated_cost else None
            ),
            actual_cost_amount=(
                request.actual_cost.amount if request.actual_cost else None
            ),
            created_at=request.created_at,
            completed_date=request.completed_date,
        )
