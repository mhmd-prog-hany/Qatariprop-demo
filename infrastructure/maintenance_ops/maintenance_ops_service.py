"""
infrastructure/maintenance_ops/maintenance_ops_service.py
==========================================================
Maintenance Operations Center — Full Enterprise Service
"""
from __future__ import annotations

import secrets
import string
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy.orm import Session

from infrastructure.database.models.enterprise_expansion_models import (
    MaintenanceAssetORM,
    MaintenanceEscalationORM,
    MaintenanceScheduleORM,
    MaintenanceTechnicianORM,
    MaintenanceWorkOrderORM,
)

_NOW = lambda: datetime.now(UTC).replace(tzinfo=None)

_SLA_HOURS = {"critical": 4, "high": 24, "medium": 72, "low": 168}
_FREQ_DELTA = {
    "daily": timedelta(days=1),
    "weekly": timedelta(weeks=1),
    "biweekly": timedelta(weeks=2),
    "monthly": timedelta(days=30),
    "quarterly": timedelta(days=90),
    "semi_annual": timedelta(days=182),
    "annual": timedelta(days=365),
}


def _gen_wo_number() -> str:
    chars = string.ascii_uppercase + string.digits
    return "WO-" + "".join(secrets.choice(chars) for _ in range(8))


class MaintenanceOpsService:

    def __init__(self, session: Session):
        self.session = session

    #  Assets 

    def create_asset(self, owner_id: int, **kwargs) -> MaintenanceAssetORM:
        asset = MaintenanceAssetORM(owner_id=owner_id, **kwargs)
        self.session.add(asset)
        self.session.flush()
        return asset

    def list_assets(self, owner_id: int, property_id: int | None = None,
                    status: str | None = None, page: int = 1, page_size: int = 20) -> tuple[list, int]:
        q = self.session.query(MaintenanceAssetORM).filter_by(owner_id=owner_id)
        if property_id:
            q = q.filter_by(property_id=property_id)
        if status:
            q = q.filter_by(status=status)
        total = q.count()
        items = q.order_by(MaintenanceAssetORM.asset_name.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def get_asset(self, owner_id: int, asset_id: int) -> MaintenanceAssetORM | None:
        return self.session.query(MaintenanceAssetORM).filter_by(id=asset_id, owner_id=owner_id).first()

    def update_asset(self, owner_id: int, asset_id: int, **kwargs) -> MaintenanceAssetORM | None:
        asset = self.get_asset(owner_id, asset_id)
        if not asset:
            return None
        for k, v in kwargs.items():
            if hasattr(asset, k):
                setattr(asset, k, v)
        asset.updated_at = _NOW()
        self.session.flush()
        return asset

    #  Technicians 

    def create_technician(self, owner_id: int, **kwargs) -> MaintenanceTechnicianORM:
        tech = MaintenanceTechnicianORM(owner_id=owner_id, **kwargs)
        self.session.add(tech)
        self.session.flush()
        return tech

    def list_technicians(self, owner_id: int, available_only: bool = False,
                         page: int = 1, page_size: int = 20) -> tuple[list, int]:
        q = self.session.query(MaintenanceTechnicianORM).filter_by(owner_id=owner_id, is_active=True)
        if available_only:
            q = q.filter_by(availability_status="available")
        total = q.count()
        items = q.order_by(MaintenanceTechnicianORM.full_name.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def get_technician(self, owner_id: int, tech_id: int) -> MaintenanceTechnicianORM | None:
        return self.session.query(MaintenanceTechnicianORM).filter_by(id=tech_id, owner_id=owner_id).first()

    def update_technician(self, owner_id: int, tech_id: int, **kwargs) -> MaintenanceTechnicianORM | None:
        tech = self.get_technician(owner_id, tech_id)
        if not tech:
            return None
        for k, v in kwargs.items():
            if hasattr(tech, k):
                setattr(tech, k, v)
        tech.updated_at = _NOW()
        self.session.flush()
        return tech

    #  Preventive Schedules 

    def create_schedule(self, owner_id: int, **kwargs) -> MaintenanceScheduleORM:
        sched = MaintenanceScheduleORM(owner_id=owner_id, **kwargs)
        # Auto-calculate next_due_at if not provided
        if not sched.next_due_at:
            delta = _FREQ_DELTA.get(sched.frequency, timedelta(days=30))
            sched.next_due_at = _NOW() + delta
        self.session.add(sched)
        self.session.flush()
        return sched

    def list_schedules(self, owner_id: int, property_id: int | None = None,
                       overdue_only: bool = False, page: int = 1, page_size: int = 20) -> tuple[list, int]:
        q = self.session.query(MaintenanceScheduleORM).filter_by(owner_id=owner_id, is_active=True)
        if property_id:
            q = q.filter_by(property_id=property_id)
        if overdue_only:
            q = q.filter(MaintenanceScheduleORM.next_due_at <= _NOW())
        total = q.count()
        items = q.order_by(MaintenanceScheduleORM.next_due_at.asc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def get_schedule(self, owner_id: int, sched_id: int) -> MaintenanceScheduleORM | None:
        return self.session.query(MaintenanceScheduleORM).filter_by(id=sched_id, owner_id=owner_id).first()

    def mark_schedule_performed(self, owner_id: int, sched_id: int) -> MaintenanceScheduleORM | None:
        sched = self.get_schedule(owner_id, sched_id)
        if not sched:
            return None
        now = _NOW()
        sched.last_performed_at = now
        delta = _FREQ_DELTA.get(sched.frequency, timedelta(days=30)) * sched.frequency_interval
        sched.next_due_at = now + delta
        sched.updated_at = now
        self.session.flush()
        return sched

    def get_upcoming_schedule(self, owner_id: int, days: int = 14) -> list[MaintenanceScheduleORM]:
        cutoff = _NOW() + timedelta(days=days)
        return (
            self.session.query(MaintenanceScheduleORM)
            .filter_by(owner_id=owner_id, is_active=True)
            .filter(MaintenanceScheduleORM.next_due_at <= cutoff)
            .order_by(MaintenanceScheduleORM.next_due_at.asc())
            .all()
        )

    #  Work Orders 

    def create_work_order(self, owner_id: int, **kwargs) -> MaintenanceWorkOrderORM:
        priority = kwargs.get("priority", "medium")
        sla_h = _SLA_HOURS.get(priority, 72)
        wo = MaintenanceWorkOrderORM(
            owner_id=owner_id,
            work_order_number=_gen_wo_number(),
            sla_hours=sla_h,
            sla_deadline_at=_NOW() + timedelta(hours=sla_h),
            **kwargs,
        )
        self.session.add(wo)
        self.session.flush()
        return wo

    def list_work_orders(self, owner_id: int, status: str | None = None,
                         property_id: int | None = None, technician_id: int | None = None,
                         page: int = 1, page_size: int = 20) -> tuple[list, int]:
        q = self.session.query(MaintenanceWorkOrderORM).filter_by(owner_id=owner_id)
        if status:
            q = q.filter_by(status=status)
        if property_id:
            q = q.filter_by(property_id=property_id)
        if technician_id:
            q = q.filter_by(assigned_technician_id=technician_id)
        total = q.count()
        items = q.order_by(MaintenanceWorkOrderORM.created_at.desc()).offset((page - 1) * page_size).limit(page_size).all()
        return items, total

    def get_work_order(self, owner_id: int, wo_id: int) -> MaintenanceWorkOrderORM | None:
        return self.session.query(MaintenanceWorkOrderORM).filter_by(id=wo_id, owner_id=owner_id).first()

    def update_work_order_status(
        self, owner_id: int, wo_id: int, new_status: str,
        notes: str = "", actual_cost: Decimal | None = None,
        rating: int | None = None,
    ) -> MaintenanceWorkOrderORM | None:
        wo = self.get_work_order(owner_id, wo_id)
        if not wo:
            return None
        now = _NOW()
        prev = wo.status
        wo.status = new_status
        wo.updated_at = now
        if notes:
            wo.completion_notes = notes
        if actual_cost is not None:
            wo.actual_cost_qar = actual_cost
        if rating is not None:
            wo.technician_rating = rating

        if new_status == "in_progress" and not wo.started_at:
            wo.started_at = now
        if new_status == "completed":
            wo.completed_at = now
            if wo.started_at:
                diff_h = (now - wo.started_at).total_seconds() / 3600
                wo.actual_duration_hours = Decimal(str(round(diff_h, 2)))
            # Update technician stats
            if wo.assigned_technician_id:
                tech = self.session.query(MaintenanceTechnicianORM).filter_by(
                    id=wo.assigned_technician_id, owner_id=owner_id
                ).first()
                if tech:
                    tech.completed_jobs += 1
                    tech.current_workload = max(0, tech.current_workload - 1)
                    tech.updated_at = now

        # Check SLA breach
        if wo.sla_deadline_at and now > wo.sla_deadline_at and new_status not in ("completed", "cancelled"):
            wo.sla_breached = True

        # Log escalation if status goes backward or manual escalation
        if prev in ("open", "in_progress") and new_status == "escalated":
            esc = MaintenanceEscalationORM(
                work_order_id=wo.id,
                owner_id=owner_id,
                escalation_reason=notes or "Manual escalation",
                previous_status=prev,
                new_status=new_status,
            )
            self.session.add(esc)

        self.session.flush()
        return wo

    def assign_technician(self, owner_id: int, wo_id: int, tech_id: int) -> MaintenanceWorkOrderORM | None:
        wo = self.get_work_order(owner_id, wo_id)
        tech = self.get_technician(owner_id, tech_id)
        if not wo or not tech:
            return None
        # Unassign previous
        if wo.assigned_technician_id and wo.assigned_technician_id != tech_id:
            prev_tech = self.session.query(MaintenanceTechnicianORM).filter_by(
                id=wo.assigned_technician_id, owner_id=owner_id
            ).first()
            if prev_tech:
                prev_tech.current_workload = max(0, prev_tech.current_workload - 1)

        wo.assigned_technician_id = tech_id
        wo.updated_at = _NOW()
        tech.current_workload += 1
        if tech.current_workload >= tech.max_concurrent_jobs:
            tech.availability_status = "busy"
        self.session.flush()
        return wo

    def get_calendar_events(self, owner_id: int, start: datetime, end: datetime) -> list[dict]:
        """Return work orders and schedules as calendar events."""
        events = []

        # Work orders in range
        wos = (
            self.session.query(MaintenanceWorkOrderORM)
            .filter_by(owner_id=owner_id)
            .filter(
                MaintenanceWorkOrderORM.scheduled_date >= start,
                MaintenanceWorkOrderORM.scheduled_date <= end,
            )
            .all()
        )
        for wo in wos:
            color = {
                "open": "#3b82f6", "in_progress": "#f59e0b",
                "completed": "#10b981", "escalated": "#ef4444",
                "cancelled": "#6b7280",
            }.get(wo.status, "#6b7280")
            events.append({
                "id": f"wo-{wo.id}",
                "title": wo.title,
                "start": wo.scheduled_date.isoformat() if wo.scheduled_date else None,
                "color": color,
                "type": "work_order",
                "status": wo.status,
                "priority": wo.priority,
            })

        # Preventive schedules in range
        scheds = (
            self.session.query(MaintenanceScheduleORM)
            .filter_by(owner_id=owner_id, is_active=True)
            .filter(
                MaintenanceScheduleORM.next_due_at >= start,
                MaintenanceScheduleORM.next_due_at <= end,
            )
            .all()
        )
        for s in scheds:
            events.append({
                "id": f"sched-{s.id}",
                "title": s.schedule_name,
                "start": s.next_due_at.isoformat() if s.next_due_at else None,
                "color": "#8b5cf6",
                "type": "preventive",
                "status": "scheduled",
                "priority": "medium",
            })

        return events

    def get_dashboard_kpis(self, owner_id: int) -> dict:
        """Return maintenance KPI summary."""
        all_wo = self.session.query(MaintenanceWorkOrderORM).filter_by(owner_id=owner_id).all()
        now = _NOW()

        total = len(all_wo)
        open_count = sum(1 for w in all_wo if w.status == "open")
        in_progress = sum(1 for w in all_wo if w.status == "in_progress")
        completed = sum(1 for w in all_wo if w.status == "completed")
        overdue = sum(1 for w in all_wo if w.sla_deadline_at and now > w.sla_deadline_at and w.status not in ("completed", "cancelled"))
        total_cost = sum(float(w.actual_cost_qar or 0) for w in all_wo if w.status == "completed")
        avg_completion = None
        completed_times = [float(w.actual_duration_hours) for w in all_wo if w.actual_duration_hours and w.status == "completed"]
        if completed_times:
            avg_completion = round(sum(completed_times) / len(completed_times), 1)

        completion_rate = round((completed / total) * 100, 1) if total else 0

        upcoming_pm = len(self.get_upcoming_schedule(owner_id, days=7))

        return {
            "total_work_orders": total,
            "open": open_count,
            "in_progress": in_progress,
            "completed": completed,
            "overdue": overdue,
            "completion_rate_pct": completion_rate,
            "avg_completion_hours": avg_completion,
            "total_cost_qar": round(total_cost, 2),
            "upcoming_preventive_7d": upcoming_pm,
        }
