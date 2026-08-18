"""
infrastructure/database/repositories/maintenance_repository.py
Multi-tenant: all queries scoped via owner_id.
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from application.interfaces import IMaintenanceRepository
from domain.models.enums import MaintenanceCategory, MaintenancePriority, MaintenanceStatus
from domain.models.maintenance import MaintenanceRequest, MaintenanceUpdate
from domain.value_objects.money import Money
from infrastructure.database.models.maintenance_model import MaintenanceORM
from infrastructure.multitenancy.guards import apply_owner_filter
from infrastructure.multitenancy.context import require_tenant_context

logger = logging.getLogger(__name__)


class SQLAlchemyMaintenanceRepository(IMaintenanceRepository):

    def __init__(self, session: Session) -> None:
        self._session = session

    def get_by_id(self, request_id: int) -> MaintenanceRequest | None:
        stmt = select(MaintenanceORM).where(MaintenanceORM.id == request_id)
        stmt = apply_owner_filter(stmt, MaintenanceORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_by_reference(self, reference_number: str) -> MaintenanceRequest | None:
        stmt = select(MaintenanceORM).where(MaintenanceORM.reference_number == reference_number)
        stmt = apply_owner_filter(stmt, MaintenanceORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        return self._to_domain(orm) if orm else None

    def get_all(self, property_id=None, tenant_id=None, status=None,
                priority=None, category=None, page=1, page_size=20):
        stmt = select(MaintenanceORM)
        stmt = apply_owner_filter(stmt, MaintenanceORM)
        if property_id:
            stmt = stmt.where(MaintenanceORM.property_id == property_id)
        if tenant_id:
            stmt = stmt.where(MaintenanceORM.tenant_id == tenant_id)
        if status:
            stmt = stmt.where(MaintenanceORM.status == status)
        if priority:
            stmt = stmt.where(MaintenanceORM.priority == priority)
        if category:
            stmt = stmt.where(MaintenanceORM.category == category)

        count_stmt = select(func.count()).select_from(stmt.subquery())
        total = self._session.execute(count_stmt).scalar() or 0

        stmt = stmt.order_by(MaintenanceORM.created_at.desc())
        stmt = stmt.offset((page - 1) * page_size).limit(page_size)
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows], total

    def get_open_by_property(self, property_id: int) -> list[MaintenanceRequest]:
        """Get all open maintenance requests for a property."""
        stmt = select(MaintenanceORM).where(
            MaintenanceORM.property_id == property_id,
            MaintenanceORM.status.in_(["pending", "in_progress", "scheduled"]),
        )
        stmt = apply_owner_filter(stmt, MaintenanceORM)
        stmt = stmt.order_by(MaintenanceORM.created_at.desc())
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows]

    def get_assigned_to_user(self, user_id: int) -> list[MaintenanceRequest]:
        """Get all maintenance requests assigned to a user."""
        stmt = select(MaintenanceORM).where(
            MaintenanceORM.assigned_to_user_id == user_id,
            MaintenanceORM.status.in_(["pending", "in_progress", "scheduled"]),
        )
        stmt = apply_owner_filter(stmt, MaintenanceORM)
        stmt = stmt.order_by(MaintenanceORM.created_at.desc())
        rows = self._session.execute(stmt).scalars().all()
        return [self._to_domain(r) for r in rows]

    def count_by_status(self) -> dict[str, int]:
        stmt = select(MaintenanceORM.status, func.count(MaintenanceORM.id))
        stmt = apply_owner_filter(stmt, MaintenanceORM)
        stmt = stmt.group_by(MaintenanceORM.status)
        return {row[0]: row[1] for row in self._session.execute(stmt).all()}

    def save(self, req: MaintenanceRequest) -> MaintenanceRequest:
        if req.id is None:
            ctx = require_tenant_context()
            orm = self._from_domain(req)
            orm.owner_id = ctx.owner_id
            self._session.add(orm)
            self._session.flush()
            return self._to_domain(orm)
        else:
            stmt = select(MaintenanceORM).where(MaintenanceORM.id == req.id)
            stmt = apply_owner_filter(stmt, MaintenanceORM)
            orm = self._session.execute(stmt).scalar_one_or_none()
            if orm:
                self._update_orm(orm, req)
                self._session.flush()
                return self._to_domain(orm)
        return req

    def delete(self, request_id: int) -> bool:
        stmt = select(MaintenanceORM).where(MaintenanceORM.id == request_id)
        stmt = apply_owner_filter(stmt, MaintenanceORM)
        orm = self._session.execute(stmt).scalar_one_or_none()
        if orm:
            self._session.delete(orm)
            self._session.flush()
            return True
        return False

    def get_next_reference_number(self) -> str:
        from datetime import date as dt
        year = dt.today().year
        stmt = select(func.count(MaintenanceORM.id))
        count = self._session.execute(stmt).scalar() or 0
        return f"MNT-{year}-{count + 1:04d}"

    def _to_domain(self, orm: MaintenanceORM) -> MaintenanceRequest:
        updates = []
        try:
            raw = json.loads(orm.updates_json or "[]")
            for u in raw:
                updates.append(MaintenanceUpdate(
                    status=u.get("status", ""),
                    note=u.get("note", ""),
                    updated_by=u.get("updated_by", ""),
                    updated_at=datetime.fromisoformat(u["updated_at"]) if u.get("updated_at") else None,
                ))
        except Exception:
            pass

        estimated_cost = Money(orm.estimated_cost_amount, orm.cost_currency) if orm.estimated_cost_amount else None
        actual_cost = Money(orm.actual_cost_amount, orm.cost_currency) if orm.actual_cost_amount else None

        return MaintenanceRequest(
            id=orm.id,
            reference_number=orm.reference_number,
            property_id=orm.property_id,
            tenant_id=orm.tenant_id,
            contract_id=orm.contract_id,
            category=MaintenanceCategory(orm.category),
            priority=MaintenancePriority(orm.priority),
            status=MaintenanceStatus(orm.status),
            title=orm.title, title_ar=orm.title_ar,
            description=orm.description, description_ar=orm.description_ar,
            location_in_unit=orm.location_in_unit,
            preferred_schedule=orm.preferred_schedule,
            assigned_to_user_id=orm.assigned_to_user_id,
            assigned_to_name=orm.assigned_to_name,
            assigned_at=orm.assigned_at,
            estimated_cost=estimated_cost,
            actual_cost=actual_cost,
            is_billable_to_tenant=orm.is_billable_to_tenant,
            scheduled_date=orm.scheduled_date,
            completed_date=orm.completed_date,
            updates=updates,
            tenant_rating=orm.tenant_rating,
            tenant_feedback=orm.tenant_feedback,
            notes=orm.notes,
            created_at=orm.created_at,
            updated_at=orm.updated_at,
        )

    def _from_domain(self, req: MaintenanceRequest) -> MaintenanceORM:
        updates_json = json.dumps([
            {"status": u.status, "note": u.note, "updated_by": u.updated_by,
             "updated_at": u.updated_at.isoformat() if u.updated_at else None}
            for u in (req.updates or [])
        ])
        return MaintenanceORM(
            reference_number=req.reference_number,
            property_id=req.property_id, tenant_id=req.tenant_id,
            contract_id=req.contract_id,
            category=req.category.value, priority=req.priority.value,
            status=req.status.value,
            title=req.title, title_ar=req.title_ar,
            description=req.description, description_ar=req.description_ar,
            location_in_unit=req.location_in_unit,
            preferred_schedule=req.preferred_schedule,
            assigned_to_user_id=req.assigned_to_user_id,
            assigned_to_name=req.assigned_to_name, assigned_at=req.assigned_at,
            estimated_cost_amount=req.estimated_cost.amount if req.estimated_cost else None,
            actual_cost_amount=req.actual_cost.amount if req.actual_cost else None,
            cost_currency=req.estimated_cost.currency if req.estimated_cost else "QAR",
            is_billable_to_tenant=req.is_billable_to_tenant,
            scheduled_date=req.scheduled_date, completed_date=req.completed_date,
            updates_json=updates_json,
            tenant_rating=req.tenant_rating, tenant_feedback=req.tenant_feedback,
            notes=req.notes,
        )

    def _update_orm(self, orm: MaintenanceORM, req: MaintenanceRequest) -> None:
        orm.status = req.status.value; orm.priority = req.priority.value
        orm.title = req.title; orm.description = req.description
        orm.assigned_to_user_id = req.assigned_to_user_id
        orm.assigned_to_name = req.assigned_to_name; orm.assigned_at = req.assigned_at
        orm.estimated_cost_amount = req.estimated_cost.amount if req.estimated_cost else None
        orm.actual_cost_amount = req.actual_cost.amount if req.actual_cost else None
        orm.scheduled_date = req.scheduled_date; orm.completed_date = req.completed_date
        orm.notes = req.notes; orm.tenant_rating = req.tenant_rating
        orm.tenant_feedback = req.tenant_feedback
        updates_json = json.dumps([
            {"status": u.status, "note": u.note, "updated_by": u.updated_by,
             "updated_at": u.updated_at.isoformat() if u.updated_at else None}
            for u in (req.updates or [])
        ])
        orm.updates_json = updates_json
        orm.updated_at = datetime.now(UTC).replace(tzinfo=None)
