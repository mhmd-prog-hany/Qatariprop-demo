"""
infrastructure/database/repositories/tenant_repository.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Multi-tenant tenant repository — all queries scoped to owner.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from application.interfaces import ITenantRepository
from domain.models.tenant import EmergencyContact, Tenant
from domain.value_objects.address import ContactInfo
from infrastructure.database.models.tenant_model import TenantORM
from infrastructure.multitenancy.guards import apply_owner_filter, assert_owns
from infrastructure.multitenancy.context import require_tenant_context

logger = logging.getLogger(__name__)


class SQLAlchemyTenantRepository(ITenantRepository):

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, tenant_id: int) -> Tenant | None:
        stmt = select(TenantORM).where(TenantORM.id == tenant_id)
        stmt = apply_owner_filter(stmt, TenantORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_by_reference(self, reference_code: str) -> Tenant | None:
        stmt = select(TenantORM).where(TenantORM.reference_code == reference_code)
        stmt = apply_owner_filter(stmt, TenantORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_by_national_id(self, national_id: str) -> Tenant | None:
        stmt = select(TenantORM).where(TenantORM.national_id == national_id)
        stmt = apply_owner_filter(stmt, TenantORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_all(self, search=None, is_blacklisted=None, page=1, page_size=20):
        stmt = select(TenantORM)
        stmt = apply_owner_filter(stmt, TenantORM)
        if search:
            like = f"%{search}%"
            stmt = stmt.where(or_(
                TenantORM.first_name.ilike(like),
                TenantORM.last_name.ilike(like),
                TenantORM.email.ilike(like),
                TenantORM.phone.ilike(like),
                TenantORM.national_id.ilike(like),
            ))
        if is_blacklisted is not None:
            stmt = stmt.where(TenantORM.is_blacklisted == is_blacklisted)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = self._session.execute(count_stmt).scalar() or 0

        stmt = stmt.order_by(TenantORM.created_at.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows], total

    def save(self, tenant: Tenant) -> Tenant:
        if tenant.id is None:
            ctx = require_tenant_context()
            orm = self._from_domain(tenant)
            orm.owner_id = ctx.owner_id
            self._session.add(orm)
            self._session.flush()
            return self._to_domain(orm)
        else:
            stmt = select(TenantORM).where(TenantORM.id == tenant.id)
            stmt = apply_owner_filter(stmt, TenantORM)
            orm = self._session.execute(stmt).scalar_one_or_none()
            if orm:
                self._update_orm(orm, tenant)
                self._session.flush()
                return self._to_domain(orm)
        return tenant

    def delete(self, tenant_id: int) -> bool:
        stmt = select(TenantORM).where(TenantORM.id == tenant_id)
        stmt = apply_owner_filter(stmt, TenantORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        if orm:
            self._session.delete(orm)
            self._session.flush()
            return True
        return False

    def get_next_reference_code(self) -> str:
        from datetime import date
        year = date.today().year
        stmt = select(func.count(TenantORM.id))
        count = self._session.execute(stmt).scalar() or 0
        return f"TEN-{year}-{count + 1:04d}"

    def _to_domain(self, orm: TenantORM) -> Tenant:
        contact = ContactInfo(
            phone=orm.phone, email=orm.email,
            whatsapp=orm.whatsapp, phone_alt=orm.phone_alt,
        )
        emergency = EmergencyContact(
            name=orm.emergency_name,
            relationship=orm.emergency_relationship,
            phone=orm.emergency_phone,
        ) if orm.emergency_name else None

        return Tenant(
            id=orm.id, owner_id=orm.owner_id,
            user_id=orm.user_id,
            reference_code=orm.reference_code,
            first_name=orm.first_name, last_name=orm.last_name,
            first_name_ar=orm.first_name_ar, last_name_ar=orm.last_name_ar,
            national_id=orm.national_id, nationality=orm.nationality,
            date_of_birth=orm.date_of_birth, gender=orm.gender,
            occupation=orm.occupation, employer_name=orm.employer_name,
            contact=contact,
            is_corporate=orm.is_corporate,
            company_name=orm.company_name, company_name_ar=orm.company_name_ar,
            commercial_registration=orm.commercial_registration,
            id_document_path=orm.id_document_path,
            id_expiry_date=orm.id_expiry_date,
            profile_photo=orm.profile_photo,
            emergency_contact=emergency,
            notes=orm.notes,
            is_blacklisted=orm.is_blacklisted,
            blacklist_reason=orm.blacklist_reason,
            blacklisted_at=orm.blacklisted_at,
            is_active=orm.is_active,
            created_at=orm.created_at, updated_at=orm.updated_at,
        )

    def _from_domain(self, t: Tenant) -> TenantORM:
        return TenantORM(
            user_id=t.user_id,
            reference_code=t.reference_code,
            first_name=t.first_name, last_name=t.last_name,
            first_name_ar=t.first_name_ar, last_name_ar=t.last_name_ar,
            national_id=t.national_id, nationality=t.nationality,
            date_of_birth=t.date_of_birth, gender=t.gender,
            occupation=t.occupation, employer_name=t.employer_name,
            phone=t.contact.phone, email=t.contact.email,
            whatsapp=t.contact.whatsapp, phone_alt=t.contact.phone_alt,
            is_corporate=t.is_corporate,
            company_name=t.company_name, company_name_ar=t.company_name_ar,
            commercial_registration=t.commercial_registration,
            id_document_path=t.id_document_path, id_expiry_date=t.id_expiry_date,
            profile_photo=t.profile_photo,
            emergency_name=t.emergency_contact.name if t.emergency_contact else "",
            emergency_relationship=t.emergency_contact.relationship if t.emergency_contact else "",
            emergency_phone=t.emergency_contact.phone if t.emergency_contact else "",
            notes=t.notes, is_blacklisted=t.is_blacklisted,
            blacklist_reason=t.blacklist_reason, blacklisted_at=t.blacklisted_at,
            is_active=t.is_active,
        )

    def _update_orm(self, orm: TenantORM, t: Tenant) -> None:
        orm.user_id = t.user_id
        orm.first_name = t.first_name; orm.last_name = t.last_name
        orm.first_name_ar = t.first_name_ar; orm.last_name_ar = t.last_name_ar
        orm.nationality = t.nationality; orm.date_of_birth = t.date_of_birth
        orm.gender = t.gender; orm.occupation = t.occupation
        orm.employer_name = t.employer_name
        orm.phone = t.contact.phone; orm.email = t.contact.email
        orm.whatsapp = t.contact.whatsapp; orm.phone_alt = t.contact.phone_alt
        orm.is_corporate = t.is_corporate; orm.company_name = t.company_name
        orm.notes = t.notes; orm.is_blacklisted = t.is_blacklisted
        orm.blacklist_reason = t.blacklist_reason; orm.is_active = t.is_active
        orm.updated_at = datetime.now(UTC).replace(tzinfo=None)
