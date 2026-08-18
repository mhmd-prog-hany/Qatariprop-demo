"""
application/services/property_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Property management service — the core of PropTech operations.
خدمة إدارة العقارات — جوهر عمليات PropTech.
"""

from __future__ import annotations

import logging
from datetime import UTC
from decimal import Decimal

from application.dto import PropertyCreateDTO, PropertyResponseDTO, PropertyUpdateDTO
from application.interfaces import IPropertyRepository
from domain.exceptions import (
    AuthorizationError,
    PropertyNotFoundError,
)
from domain.models.enums import PropertyStatus
from domain.models.property import Property
from domain.models.user import User
from domain.value_objects.address import Address
from domain.value_objects.money import Money

logger = logging.getLogger(__name__)


class PropertyService:
    """
    Property management service.

    Handles the full lifecycle of property records:
    creation, editing, status management, and queries.

    خدمة إدارة العقارات. تتعامل مع دورة حياة سجلات العقارات
    الكاملة: الإنشاء والتعديل وإدارة الحالة والاستعلامات.
    """

    def __init__(self, property_repository: IPropertyRepository) -> None:
        self._repo = property_repository

    # ------------------------------------------------------------------
    # Create
    # ------------------------------------------------------------------

    def create_property(
        self, dto: PropertyCreateDTO, current_user: User
    ) -> Property:
        """
        Create a new property.

        Args:
            dto: Property creation data.
            current_user: The user performing the action.

        Returns:
            Created Property entity.

        Raises:
            AuthorizationError: If user cannot create properties.
        """
        if not (current_user.is_admin or current_user.is_owner):
            raise AuthorizationError("Only admins and owners can create properties")

        # Owners can only create for themselves
        owner_id = dto.owner_id
        if current_user.is_owner:
            owner_id = current_user.id  # type: ignore[assignment]

        address = Address(
            street=dto.street,
            zone=dto.zone,
            building=dto.building,
            floor=dto.floor,
            unit=dto.unit,
            city=dto.city,
            country=dto.country,
            street_ar=dto.street_ar,
            zone_ar=dto.zone_ar,
        )

        monthly_rent = Money.of(dto.monthly_rent, dto.currency)
        security_deposit = Money.of(dto.security_deposit, dto.currency)

        reference_code = self._repo.get_next_reference_code()

        property_ = Property(
            id=None,
            owner_id=owner_id,
            reference_code=reference_code,
            name=dto.name,
            name_ar=dto.name_ar,
            property_type=dto.property_type,
            status=PropertyStatus.AVAILABLE,
            address=address,
            monthly_rent=monthly_rent,
            security_deposit=security_deposit,
            bedrooms=dto.bedrooms,
            bathrooms=dto.bathrooms,
            area_sqm=dto.area_sqm,
            floor_number=dto.floor_number,
            total_floors=dto.total_floors,
            year_built=dto.year_built,
            parking_spaces=dto.parking_spaces,
            furnishing_status=dto.furnishing_status,
            has_pool=dto.has_pool,
            has_gym=dto.has_gym,
            has_elevator=dto.has_elevator,
            has_balcony=dto.has_balcony,
            has_garden=dto.has_garden,
            pets_allowed=dto.pets_allowed,
            description=dto.description,
            description_ar=dto.description_ar,
            notes=dto.notes,
        )

        saved = self._repo.save(property_)
        logger.info("Property created: %s (ref=%s)", saved.name, saved.reference_code)
        return saved

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    def get_property(self, property_id: int, current_user: User) -> Property:
        """Get a property by ID."""
        prop = self._repo.get_by_id(property_id)
        if not prop:
            raise PropertyNotFoundError(property_id)

        # Owners can only see their own properties
        if current_user.is_owner and prop.owner_id != current_user.id:
            raise AuthorizationError("Access denied to this property")

        return prop

    def list_properties(
        self,
        current_user: User,
        status: str | None = None,
        property_type: str | None = None,
        city: str | None = None,
        page: int = 1,
        page_size: int = 20,
    ) -> tuple[list[Property], int]:
        """
        List properties with filters.

        Returns:
            Tuple of (properties, total_count).
        """
        owner_id = None
        if current_user.is_owner:
            owner_id = current_user.id

        return self._repo.get_all(
            owner_id=owner_id,
            status=status,
            property_type=property_type,
            city=city,
            page=page,
            page_size=page_size,
        )

    # ------------------------------------------------------------------
    # Update
    # ------------------------------------------------------------------

    def update_property(
        self, property_id: int, dto: PropertyUpdateDTO, current_user: User
    ) -> Property:
        """
        Update an existing property.

        Args:
            property_id: ID of property to update.
            dto: Fields to update (None fields are unchanged).
            current_user: The user performing the action.

        Returns:
            Updated Property entity.
        """
        prop = self.get_property(property_id, current_user)

        if not current_user.can_manage_property(prop.owner_id):
            raise AuthorizationError("Cannot manage this property")

        # Apply updates
        if dto.name is not None:
            prop.name = dto.name
        if dto.name_ar is not None:
            prop.name_ar = dto.name_ar
        if dto.monthly_rent is not None:
            prop.monthly_rent = Money.of(dto.monthly_rent, prop.monthly_rent.currency)
        if dto.security_deposit is not None:
            prop.security_deposit = Money.of(dto.security_deposit, prop.security_deposit.currency)
        if dto.status is not None:
            prop.status = dto.status
        if dto.bedrooms is not None:
            prop.bedrooms = dto.bedrooms
        if dto.bathrooms is not None:
            prop.bathrooms = dto.bathrooms
        if dto.area_sqm is not None:
            prop.area_sqm = dto.area_sqm
        if dto.furnishing_status is not None:
            prop.furnishing_status = dto.furnishing_status
        if dto.has_pool is not None:
            prop.has_pool = dto.has_pool
        if dto.has_gym is not None:
            prop.has_gym = dto.has_gym
        if dto.has_elevator is not None:
            prop.has_elevator = dto.has_elevator
        if dto.has_balcony is not None:
            prop.has_balcony = dto.has_balcony
        if dto.has_garden is not None:
            prop.has_garden = dto.has_garden
        if dto.pets_allowed is not None:
            prop.pets_allowed = dto.pets_allowed
        if dto.description is not None:
            prop.description = dto.description
        if dto.description_ar is not None:
            prop.description_ar = dto.description_ar
        if dto.notes is not None:
            prop.notes = dto.notes

        from datetime import datetime
        prop.updated_at = datetime.now(UTC).replace(tzinfo=None)

        saved = self._repo.save(prop)
        logger.info("Property updated: %s (id=%d)", saved.name, saved.id)  # type: ignore[arg-type]
        return saved

    # ------------------------------------------------------------------
    # Delete
    # ------------------------------------------------------------------

    def delete_property(self, property_id: int, current_user: User) -> None:
        """
        Delete a property (only if not occupied).

        Args:
            property_id: Property to delete.
            current_user: Must be admin or the property owner.
        """
        prop = self.get_property(property_id, current_user)

        if not current_user.can_manage_property(prop.owner_id):
            raise AuthorizationError("Cannot delete this property")

        if prop.status == PropertyStatus.OCCUPIED:
            from domain.exceptions import BusinessRuleViolationError
            raise BusinessRuleViolationError(
                f"Cannot delete property {property_id}: it is currently occupied"
            )

        self._repo.delete(property_id)
        logger.info("Property deleted: id=%d", property_id)

    # ------------------------------------------------------------------
    # Statistics
    # ------------------------------------------------------------------

    def get_statistics(
        self, current_user: User
    ) -> dict[str, object]:
        """
        Get property statistics for dashboard.

        Returns:
            Dict with counts by status, occupancy rate, etc.
        """
        owner_id = current_user.id if current_user.is_owner else None
        counts = self._repo.count_by_status(owner_id=owner_id)

        total = sum(counts.values())
        occupied = counts.get("occupied", 0)
        available = counts.get("available", 0)
        maintenance = counts.get("maintenance", 0)

        occupancy_rate = Decimal("0")
        if total > 0:
            occupancy_rate = Decimal(str(occupied / total * 100)).quantize(Decimal("0.1"))

        return {
            "total": total,
            "occupied": occupied,
            "available": available,
            "maintenance": maintenance,
            "reserved": counts.get("reserved", 0),
            "inactive": counts.get("inactive", 0),
            "occupancy_rate": occupancy_rate,
            "counts_by_status": counts,
        }

    def to_response_dto(self, prop: Property) -> PropertyResponseDTO:
        """Convert Property entity to response DTO."""
        return PropertyResponseDTO(
            id=prop.id,  # type: ignore[arg-type]
            reference_code=prop.reference_code,
            name=prop.name,
            name_ar=prop.name_ar,
            property_type=prop.property_type,
            status=prop.status,
            monthly_rent_amount=prop.monthly_rent.amount,
            monthly_rent_currency=prop.monthly_rent.currency,
            security_deposit_amount=prop.security_deposit.amount,
            bedrooms=prop.bedrooms,
            bathrooms=prop.bathrooms,
            area_sqm=prop.area_sqm,
            furnishing_status=prop.furnishing_status,
            city=prop.address.city,
            zone=prop.address.zone,
            owner_id=prop.owner_id,
            created_at=prop.created_at,
        )
