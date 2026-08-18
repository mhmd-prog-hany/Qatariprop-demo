"""
application/services/tenant_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Tenant management service.
خدمة إدارة المستأجرين.
"""

from __future__ import annotations

import logging
from datetime import UTC

from application.dto import TenantCreateDTO, TenantResponseDTO, TenantUpdateDTO
from application.interfaces import IContractRepository, ITenantRepository
from domain.exceptions import (
    AuthorizationError,
    TenantHasActiveContractError,
    TenantNotFoundError,
)
from domain.models.tenant import Tenant
from domain.models.user import User
from domain.value_objects.address import ContactInfo

logger = logging.getLogger(__name__)


class TenantService:
    """Tenant management service."""

    def __init__(
        self,
        tenant_repository: ITenantRepository,
        contract_repository: IContractRepository,
    ) -> None:
        self._tenants = tenant_repository
        self._contracts = contract_repository

    def create_tenant(self, dto: TenantCreateDTO, current_user: User) -> Tenant:
        """Create a new tenant record."""
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Only admins and owners can create tenants")

        from domain.exceptions import ValidationError
        existing = self._tenants.get_by_national_id(dto.national_id)
        if existing:
            raise ValidationError("national_id", f"National ID already registered: {dto.national_id}")

        contact = ContactInfo(
            phone=dto.phone,
            email=dto.email,
            whatsapp=dto.whatsapp,
        )

        reference_code = self._tenants.get_next_reference_code()

        tenant = Tenant(
            id=None,
            reference_code=reference_code,
            first_name=dto.first_name,
            last_name=dto.last_name,
            first_name_ar=dto.first_name_ar,
            last_name_ar=dto.last_name_ar,
            national_id=dto.national_id,
            contact=contact,
            nationality=dto.nationality,
            date_of_birth=dto.date_of_birth,
            gender=dto.gender,
            occupation=dto.occupation,
            employer_name=dto.employer_name,
            is_corporate=dto.is_corporate,
            company_name=dto.company_name,
            company_name_ar=dto.company_name_ar,
            commercial_registration=dto.commercial_registration,
            notes=dto.notes,
        )

        saved = self._tenants.save(tenant)
        logger.info("Tenant created: %s (ref=%s)", saved.full_name, saved.reference_code)
        return saved

    def get_tenant(self, tenant_id: int, current_user: User) -> Tenant:
        """Get tenant by ID with auth check."""
        tenant = self._tenants.get_by_id(tenant_id)
        if not tenant:
            raise TenantNotFoundError(tenant_id)
        if current_user.is_tenant and tenant.user_id != current_user.id:
            raise AuthorizationError("Access denied")
        return tenant

    def list_tenants(
        self,
        current_user: User,
        search: str | None = None,
        is_blacklisted: bool | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Tenant], int]:
        """List tenants with optional search filter."""
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Permission denied")
        return self._tenants.get_all(
            search=search,
            is_blacklisted=is_blacklisted,
            page=page,
            page_size=page_size,
        )

    def update_tenant(
        self, tenant_id: int, dto: TenantUpdateDTO, current_user: User
    ) -> Tenant:
        """Update tenant details."""
        tenant = self.get_tenant(tenant_id, current_user)

        if dto.first_name is not None:
            tenant.first_name = dto.first_name
        if dto.last_name is not None:
            tenant.last_name = dto.last_name
        if dto.first_name_ar is not None:
            tenant.first_name_ar = dto.first_name_ar
        if dto.last_name_ar is not None:
            tenant.last_name_ar = dto.last_name_ar
        if dto.occupation is not None:
            tenant.occupation = dto.occupation
        if dto.employer_name is not None:
            tenant.employer_name = dto.employer_name
        if dto.notes is not None:
            tenant.notes = dto.notes
        if dto.date_of_birth is not None:
            tenant.date_of_birth = dto.date_of_birth
        if dto.gender is not None:
            tenant.gender = dto.gender

        # Rebuild contact if any contact field changed
        if dto.phone or dto.email or dto.whatsapp:
            tenant.contact = ContactInfo(
                phone=dto.phone or tenant.contact.phone,
                email=dto.email or tenant.contact.email,
                whatsapp=dto.whatsapp or tenant.contact.whatsapp,
            )

        from datetime import datetime
        tenant.updated_at = datetime.now(UTC).replace(tzinfo=None)
        saved = self._tenants.save(tenant)
        logger.info("Tenant updated: %s (id=%d)", saved.full_name, saved.id)  # type: ignore[arg-type]
        return saved

    def blacklist_tenant(
        self, tenant_id: int, reason: str, current_user: User
    ) -> Tenant:
        """Blacklist a tenant."""
        if not current_user.is_admin:
            raise AuthorizationError("Only admins can blacklist tenants")
        tenant = self.get_tenant(tenant_id, current_user)
        tenant.blacklist(reason)
        return self._tenants.save(tenant)

    def delete_tenant(self, tenant_id: int, current_user: User) -> None:
        """Delete tenant if no active contracts."""
        if not current_user.is_admin:
            raise AuthorizationError("Only admins can delete tenants")

        active = self._contracts.get_active_for_tenant(tenant_id)
        if active:
            raise TenantHasActiveContractError(tenant_id)

        self._tenants.delete(tenant_id)
        logger.info("Tenant deleted: id=%d", tenant_id)

    def to_response_dto(self, tenant: Tenant) -> TenantResponseDTO:
        """Convert Tenant entity to response DTO."""
        return TenantResponseDTO(
            id=tenant.id,  # type: ignore[arg-type]
            reference_code=tenant.reference_code,
            first_name=tenant.first_name,
            last_name=tenant.last_name,
            first_name_ar=tenant.first_name_ar,
            last_name_ar=tenant.last_name_ar,
            national_id=tenant.national_id,
            phone=tenant.contact.phone,
            email=tenant.contact.email,
            nationality=tenant.nationality,
            is_corporate=tenant.is_corporate,
            company_name=tenant.company_name,
            is_blacklisted=tenant.is_blacklisted,
            created_at=tenant.created_at,
        )
