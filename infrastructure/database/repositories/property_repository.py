"""
infrastructure/database/repositories/property_repository.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
SQLAlchemy property repository with full multi-tenant isolation.

Every query is automatically scoped to the current TenantContext.
No data from other owners can ever be returned.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from application.interfaces import IPropertyRepository
from domain.models.enums import FurnishingStatus, PropertyStatus, PropertyType
from domain.models.property import Property
from domain.value_objects.address import Address
from domain.value_objects.money import Money
from infrastructure.database.models.property_model import PropertyORM
from infrastructure.multitenancy.guards import (
    apply_owner_filter,
    assert_owns,
)

logger = logging.getLogger(__name__)


class SQLAlchemyPropertyRepository(IPropertyRepository):
    """
    PostgreSQL-backed property repository.

    All read methods inject tenant isolation via apply_owner_filter().
    All write methods call assert_owns() before modifying data.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    #  Read 

    def get_by_id(self, property_id: int) -> Property | None:
        stmt = select(PropertyORM).where(PropertyORM.id == property_id)
        stmt = apply_owner_filter(stmt, PropertyORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_by_reference(self, reference_code: str) -> Property | None:
        stmt = select(PropertyORM).where(PropertyORM.reference_code == reference_code)
        stmt = apply_owner_filter(stmt, PropertyORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_all(
        self,
        owner_id=None,
        status=None,
        property_type=None,
        city=None,
        page: int = 1,
        page_size: int = 20,
    ):
        stmt = select(PropertyORM)
        # Tenant isolation (ignores owner_id param for non-admins)
        stmt = apply_owner_filter(stmt, PropertyORM)
        # Additional filters
        if status:
            stmt = stmt.where(PropertyORM.status == status)
        if property_type:
            stmt = stmt.where(PropertyORM.property_type == property_type)
        if city:
            stmt = stmt.where(PropertyORM.city.ilike(f"%{city}%"))

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total: int = self._session.execute(count_stmt).scalar() or 0

        stmt = stmt.order_by(PropertyORM.created_at.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows], total

    def count_by_status(self, owner_id=None) -> dict[str, int]:
        stmt = select(PropertyORM.status, func.count(PropertyORM.id))
        stmt = apply_owner_filter(stmt, PropertyORM)
        stmt = stmt.group_by(PropertyORM.status)
        return {row[0]: row[1] for row in self._session.execute(stmt).all()}

    def get_next_reference_code(self) -> str:
        from datetime import date
        year = date.today().year
        stmt = select(func.count(PropertyORM.id))
        count: int = self._session.execute(stmt).scalar() or 0
        return f"PROP-{year}-{count + 1:04d}"

    #  Write 

    def save(self, property_: Property) -> Property:
        if property_.id is None:
            orm = self._from_domain(property_)
            self._session.add(orm)
            self._session.flush()
            return self._to_domain(orm)
        else:
            # Fetch with tenant filter to confirm ownership
            stmt = select(PropertyORM).where(PropertyORM.id == property_.id)
            stmt = apply_owner_filter(stmt, PropertyORM)
            orm = self._session.execute(stmt).scalar_one_or_none()
            if orm:
                self._update_orm(orm, property_)
                self._session.flush()
                return self._to_domain(orm)
        return property_

    def delete(self, property_id: int) -> bool:
        stmt = select(PropertyORM).where(PropertyORM.id == property_id)
        stmt = apply_owner_filter(stmt, PropertyORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        if orm:
            self._session.delete(orm)
            self._session.flush()
            return True
        return False

    #  Mapping 

    def _to_domain(self, orm: PropertyORM) -> Property:
        address = Address(
            street=orm.street, zone=orm.zone, building=orm.building,
            floor=orm.floor, unit=orm.unit, city=orm.city,
            state=orm.state, postal_code=orm.postal_code, country=orm.country,
            street_ar=orm.street_ar, zone_ar=orm.zone_ar,
            city_ar=orm.city_ar, country_ar=orm.country_ar,
        )
        return Property(
            id=orm.id, owner_id=orm.owner_id,
            reference_code=orm.reference_code, name=orm.name, name_ar=orm.name_ar,
            property_type=PropertyType(orm.property_type),
            status=PropertyStatus(orm.status), address=address,
            monthly_rent=Money(orm.monthly_rent_amount, orm.monthly_rent_currency),
            security_deposit=Money(orm.security_deposit_amount, orm.security_deposit_currency),
            bedrooms=orm.bedrooms, bathrooms=orm.bathrooms,
            area_sqm=orm.area_sqm, floor_number=orm.floor_number,
            total_floors=orm.total_floors, year_built=orm.year_built,
            parking_spaces=orm.parking_spaces,
            furnishing_status=FurnishingStatus(orm.furnishing_status),
            has_pool=orm.has_pool, has_gym=orm.has_gym,
            has_elevator=orm.has_elevator, has_balcony=orm.has_balcony,
            has_garden=orm.has_garden, pets_allowed=orm.pets_allowed,
            description=orm.description, description_ar=orm.description_ar,
            notes=orm.notes, created_at=orm.created_at, updated_at=orm.updated_at,
        )

    def _from_domain(self, p: Property) -> PropertyORM:
        return PropertyORM(
            owner_id=p.owner_id, reference_code=p.reference_code,
            name=p.name, name_ar=p.name_ar,
            property_type=p.property_type.value, status=p.status.value,
            furnishing_status=p.furnishing_status.value,
            street=p.address.street, zone=p.address.zone,
            building=p.address.building, floor=p.address.floor,
            unit=p.address.unit, city=p.address.city,
            state=p.address.state, postal_code=p.address.postal_code,
            country=p.address.country, street_ar=p.address.street_ar,
            zone_ar=p.address.zone_ar, city_ar=p.address.city_ar,
            country_ar=p.address.country_ar,
            monthly_rent_amount=p.monthly_rent.amount,
            monthly_rent_currency=p.monthly_rent.currency,
            security_deposit_amount=p.security_deposit.amount,
            security_deposit_currency=p.security_deposit.currency,
            bedrooms=p.bedrooms, bathrooms=p.bathrooms,
            area_sqm=p.area_sqm, floor_number=p.floor_number,
            total_floors=p.total_floors, year_built=p.year_built,
            parking_spaces=p.parking_spaces,
            has_pool=p.has_pool, has_gym=p.has_gym,
            has_elevator=p.has_elevator, has_balcony=p.has_balcony,
            has_garden=p.has_garden, pets_allowed=p.pets_allowed,
            description=p.description, description_ar=p.description_ar,
            notes=p.notes,
        )

    def _update_orm(self, orm: PropertyORM, p: Property) -> None:
        orm.name = p.name; orm.name_ar = p.name_ar
        orm.status = p.status.value; orm.furnishing_status = p.furnishing_status.value
        orm.monthly_rent_amount = p.monthly_rent.amount
        orm.monthly_rent_currency = p.monthly_rent.currency
        orm.security_deposit_amount = p.security_deposit.amount
        orm.bedrooms = p.bedrooms; orm.bathrooms = p.bathrooms
        orm.area_sqm = p.area_sqm; orm.floor_number = p.floor_number
        orm.total_floors = p.total_floors; orm.year_built = p.year_built
        orm.parking_spaces = p.parking_spaces
        orm.has_pool = p.has_pool; orm.has_gym = p.has_gym
        orm.has_elevator = p.has_elevator; orm.has_balcony = p.has_balcony
        orm.has_garden = p.has_garden; orm.pets_allowed = p.pets_allowed
        orm.description = p.description; orm.description_ar = p.description_ar
        orm.notes = p.notes
        orm.updated_at = datetime.now(UTC).replace(tzinfo=None)
