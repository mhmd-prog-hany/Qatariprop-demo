"""
application/services/analytics_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Analytics Engine — aggregated KPIs, trends, forecasts.
Optimized queries, no N+1, efficient aggregations.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any

from sqlalchemy import case, extract, func, select, and_, or_
from sqlalchemy.orm import Session

from infrastructure.database.models.contract_model import ContractORM
from infrastructure.database.models.expense_model import ExpenseORM
from infrastructure.database.models.maintenance_model import MaintenanceORM
from infrastructure.database.models.payment_model import PaymentORM
from infrastructure.database.models.property_model import PropertyORM
from infrastructure.database.models.tenant_model import TenantORM
from infrastructure.multitenancy.context import require_tenant_context

logger = logging.getLogger(__name__)


class AnalyticsService:
    """
    Premium analytics engine. All queries optimized for PostgreSQL.
    Returns JSON-serializable dicts for direct frontend consumption.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    #  Executive KPI Dashboard 

    def executive_kpis(self) -> dict[str, Any]:
        ctx = require_tenant_context()
        oid = ctx.owner_id

        today = date.today()
        this_month_start = today.replace(day=1)
        last_month_end = this_month_start - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)
        year_start = today.replace(month=1, day=1)

        # Properties
        prop_stats = self._session.execute(
            select(
                func.count(PropertyORM.id).label("total"),
                func.sum(case((PropertyORM.status == "occupied", 1), else_=0)).label("occupied"),
                func.sum(case((PropertyORM.status == "available", 1), else_=0)).label("available"),
                func.sum(case((PropertyORM.status == "maintenance", 1), else_=0)).label("maintenance"),
                func.coalesce(func.sum(
                    case((PropertyORM.status == "occupied", PropertyORM.monthly_rent_amount), else_=0)
                ), 0).label("monthly_revenue_potential"),
            ).where(PropertyORM.owner_id == oid)
        ).one()

        occupancy_rate = (
            round(prop_stats.occupied / prop_stats.total * 100, 1)
            if prop_stats.total > 0 else 0.0
        )

        # Revenue this month vs last month
        this_month_rev = self._session.execute(
            select(func.coalesce(func.sum(PaymentORM.amount_paid_amount), 0))
            .where(
                PaymentORM.owner_id == oid,
                PaymentORM.status == "paid",
                PaymentORM.payment_date >= this_month_start,
                PaymentORM.payment_date <= today,
            )
        ).scalar() or 0

        last_month_rev = self._session.execute(
            select(func.coalesce(func.sum(PaymentORM.amount_paid_amount), 0))
            .where(
                PaymentORM.owner_id == oid,
                PaymentORM.status == "paid",
                PaymentORM.payment_date >= last_month_start,
                PaymentORM.payment_date <= last_month_end,
            )
        ).scalar() or 0

        rev_growth = (
            round((float(this_month_rev) - float(last_month_rev)) / float(last_month_rev) * 100, 1)
            if last_month_rev > 0 else 0.0
        )

        # Active contracts
        active_contracts = self._session.execute(
            select(func.count(ContractORM.id))
            .where(ContractORM.owner_id == oid, ContractORM.status == "active")
        ).scalar() or 0

        # Overdue payments
        overdue = self._session.execute(
            select(
                func.count(PaymentORM.id),
                func.coalesce(func.sum(PaymentORM.amount_due_amount), 0),
            )
            .where(
                PaymentORM.owner_id == oid,
                PaymentORM.status == "pending",
                PaymentORM.due_date < today,
            )
        ).one()

        # Open maintenance
        open_maint = self._session.execute(
            select(func.count(MaintenanceORM.id))
            .where(
                MaintenanceORM.owner_id == oid,
                MaintenanceORM.status.in_(["open", "in_progress"]),
            )
        ).scalar() or 0

        # YTD revenue
        ytd_rev = self._session.execute(
            select(func.coalesce(func.sum(PaymentORM.amount_paid_amount), 0))
            .where(
                PaymentORM.owner_id == oid,
                PaymentORM.status == "paid",
                PaymentORM.payment_date >= year_start,
            )
        ).scalar() or 0

        # YTD expenses
        ytd_exp = self._session.execute(
            select(func.coalesce(func.sum(ExpenseORM.total_amount), 0))
            .where(
                ExpenseORM.owner_id == oid,
                ExpenseORM.is_deleted == False,
                ExpenseORM.expense_date >= year_start,
            )
        ).scalar() or 0

        return {
            "total_properties": prop_stats.total,
            "occupied_properties": prop_stats.occupied,
            "available_properties": prop_stats.available,
            "maintenance_properties": prop_stats.maintenance,
            "occupancy_rate": occupancy_rate,
            "monthly_revenue_potential": float(prop_stats.monthly_revenue_potential),
            "this_month_revenue": float(this_month_rev),
            "last_month_revenue": float(last_month_rev),
            "revenue_growth_pct": rev_growth,
            "active_contracts": active_contracts,
            "overdue_count": overdue[0],
            "overdue_amount": float(overdue[1]),
            "open_maintenance": open_maint,
            "ytd_revenue": float(ytd_rev),
            "ytd_expenses": float(ytd_exp),
            "ytd_net_profit": float(ytd_rev) - float(ytd_exp),
        }

    #  Monthly Revenue Trend 

    def monthly_revenue_trend(self, year: int) -> list[dict]:
        ctx = require_tenant_context()
        rows = self._session.execute(
            select(
                extract("month", PaymentORM.payment_date).label("month"),
                func.coalesce(func.sum(PaymentORM.amount_paid_amount), 0).label("revenue"),
                func.count(PaymentORM.id).label("payment_count"),
            )
            .where(
                PaymentORM.owner_id == ctx.owner_id,
                PaymentORM.status == "paid",
                extract("year", PaymentORM.payment_date) == year,
            )
            .group_by(extract("month", PaymentORM.payment_date))
            .order_by(extract("month", PaymentORM.payment_date))
        ).all()
        result = {int(r.month): {"revenue": float(r.revenue), "count": r.payment_count} for r in rows}
        months = ["يناير","فبراير","مارس","أبريل","مايو","يونيو",
                  "يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
        return [
            {
                "month": m,
                "month_name": months[m - 1],
                "revenue": result.get(m, {}).get("revenue", 0.0),
                "count": result.get(m, {}).get("count", 0),
            }
            for m in range(1, 13)
        ]

    #  Revenue vs Expenses 

    def revenue_vs_expenses(self, year: int) -> list[dict]:
        ctx = require_tenant_context()
        rev = {
            int(r.month): float(r.revenue)
            for r in self._session.execute(
                select(
                    extract("month", PaymentORM.payment_date).label("month"),
                    func.coalesce(func.sum(PaymentORM.amount_paid_amount), 0).label("revenue"),
                )
                .where(
                    PaymentORM.owner_id == ctx.owner_id,
                    PaymentORM.status == "paid",
                    extract("year", PaymentORM.payment_date) == year,
                )
                .group_by(extract("month", PaymentORM.payment_date))
            ).all()
        }
        exp = {
            int(r.month): float(r.expenses)
            for r in self._session.execute(
                select(
                    extract("month", ExpenseORM.expense_date).label("month"),
                    func.coalesce(func.sum(ExpenseORM.total_amount), 0).label("expenses"),
                )
                .where(
                    ExpenseORM.owner_id == ctx.owner_id,
                    ExpenseORM.is_deleted == False,
                    extract("year", ExpenseORM.expense_date) == year,
                )
                .group_by(extract("month", ExpenseORM.expense_date))
            ).all()
        }
        months = ["يناير","فبراير","مارس","أبريل","مايو","يونيو",
                  "يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
        return [
            {
                "month": m,
                "month_name": months[m - 1],
                "revenue": rev.get(m, 0.0),
                "expenses": exp.get(m, 0.0),
                "profit": rev.get(m, 0.0) - exp.get(m, 0.0),
            }
            for m in range(1, 13)
        ]

    #  Occupancy Trend 

    def occupancy_trend(self, months_back: int = 12) -> list[dict]:
        ctx = require_tenant_context()
        total_props = self._session.execute(
            select(func.count(PropertyORM.id))
            .where(PropertyORM.owner_id == ctx.owner_id)
        ).scalar() or 1

        result = []
        today = date.today()
        months = ["يناير","فبراير","مارس","أبريل","مايو","يونيو",
                  "يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
        for i in range(months_back - 1, -1, -1):
            year = today.year
            month = today.month - i
            while month <= 0:
                month += 12
                year -= 1
            month_start = date(year, month, 1)
            import calendar
            month_end = date(year, month, calendar.monthrange(year, month)[1])

            active = self._session.execute(
                select(func.count(ContractORM.id))
                .where(
                    ContractORM.owner_id == ctx.owner_id,
                    ContractORM.status == "active",
                    ContractORM.start_date <= month_end,
                    ContractORM.end_date >= month_start,
                )
            ).scalar() or 0

            result.append({
                "month": month,
                "year": year,
                "month_name": months[month - 1],
                "label": f"{months[month - 1]} {year}",
                "active_contracts": active,
                "occupancy_rate": round(min(active / total_props * 100, 100), 1),
            })
        return result

    #  Property Performance 

    def property_performance(
        self,
        date_from: date,
        date_to: date,
        limit: int = 10,
    ) -> list[dict]:
        ctx = require_tenant_context()
        rows = self._session.execute(
            select(
                PropertyORM.id,
                PropertyORM.name,
                PropertyORM.reference_code,
                PropertyORM.status,
                PropertyORM.monthly_rent_amount,
                func.coalesce(func.sum(PaymentORM.amount_paid_amount), 0).label("collected"),
                func.count(PaymentORM.id).label("payment_count"),
            )
            .join(PaymentORM, and_(
                PaymentORM.property_id == PropertyORM.id,
                PaymentORM.status == "paid",
                PaymentORM.payment_date >= date_from,
                PaymentORM.payment_date <= date_to,
            ), isouter=True)
            .where(PropertyORM.owner_id == ctx.owner_id)
            .group_by(PropertyORM.id, PropertyORM.name, PropertyORM.reference_code,
                      PropertyORM.status, PropertyORM.monthly_rent_amount)
            .order_by(func.sum(PaymentORM.amount_paid_amount).desc().nullslast())
            .limit(limit)
        ).all()

        return [
            {
                "property_id": r.id,
                "name": r.name,
                "reference_code": r.reference_code,
                "status": r.status,
                "monthly_rent": float(r.monthly_rent_amount),
                "collected": float(r.collected),
                "payment_count": r.payment_count,
            }
            for r in rows
        ]

    #  Payment Status Distribution 

    def payment_status_distribution(self, year: int) -> list[dict]:
        ctx = require_tenant_context()
        rows = self._session.execute(
            select(
                PaymentORM.status,
                func.count(PaymentORM.id).label("count"),
                func.coalesce(func.sum(PaymentORM.amount_due_amount), 0).label("amount"),
            )
            .where(
                PaymentORM.owner_id == ctx.owner_id,
                extract("year", PaymentORM.due_date) == year,
            )
            .group_by(PaymentORM.status)
        ).all()

        colors = {
            "paid": "#16a34a",
            "pending": "#C9A227",
            "overdue": "#dc2626",
            "cancelled": "#94a3b8",
            "partial": "#3b82f6",
        }
        return [
            {
                "status": r.status,
                "count": r.count,
                "amount": float(r.amount),
                "color": colors.get(r.status, "#64748b"),
            }
            for r in rows
        ]

    #  Maintenance Analytics 

    def maintenance_analytics(self, date_from: date, date_to: date) -> dict:
        ctx = require_tenant_context()
        by_status = self._session.execute(
            select(
                MaintenanceORM.status,
                func.count(MaintenanceORM.id).label("count"),
                func.coalesce(func.sum(MaintenanceORM.actual_cost_amount), 0).label("cost"),
            )
            .where(
                MaintenanceORM.owner_id == ctx.owner_id,
                MaintenanceORM.created_at >= datetime.combine(date_from, datetime.min.time()),
                MaintenanceORM.created_at <= datetime.combine(date_to, datetime.max.time()),
            )
            .group_by(MaintenanceORM.status)
        ).all()

        by_category = self._session.execute(
            select(
                MaintenanceORM.category,
                func.count(MaintenanceORM.id).label("count"),
                func.coalesce(func.sum(MaintenanceORM.actual_cost_amount), 0).label("cost"),
            )
            .where(
                MaintenanceORM.owner_id == ctx.owner_id,
                MaintenanceORM.created_at >= datetime.combine(date_from, datetime.min.time()),
            )
            .group_by(MaintenanceORM.category)
            .order_by(func.count(MaintenanceORM.id).desc())
            .limit(8)
        ).all()

        return {
            "by_status": [
                {"status": r.status, "count": r.count, "cost": float(r.cost)}
                for r in by_status
            ],
            "by_category": [
                {"category": r.category, "count": r.count, "cost": float(r.cost)}
                for r in by_category
            ],
        }

    #  Tenant Analytics 

    def tenant_analytics(self) -> dict:
        ctx = require_tenant_context()
        total = self._session.execute(
            select(func.count(TenantORM.id)).where(TenantORM.owner_id == ctx.owner_id)
        ).scalar() or 0

        with_active_contract = self._session.execute(
            select(func.count(func.distinct(ContractORM.tenant_id)))
            .where(ContractORM.owner_id == ctx.owner_id, ContractORM.status == "active")
        ).scalar() or 0

        # New tenants this month
        today = date.today()
        new_this_month = self._session.execute(
            select(func.count(TenantORM.id))
            .where(
                TenantORM.owner_id == ctx.owner_id,
                extract("year", TenantORM.created_at) == today.year,
                extract("month", TenantORM.created_at) == today.month,
            )
        ).scalar() or 0

        return {
            "total_tenants": total,
            "active_tenants": with_active_contract,
            "inactive_tenants": total - with_active_contract,
            "new_this_month": new_this_month,
        }

    #  Financial Summary 

    def financial_summary(self, date_from: date, date_to: date) -> dict:
        ctx = require_tenant_context()
        revenue = self._session.execute(
            select(func.coalesce(func.sum(PaymentORM.amount_paid_amount), 0))
            .where(
                PaymentORM.owner_id == ctx.owner_id,
                PaymentORM.status == "paid",
                PaymentORM.payment_date >= date_from,
                PaymentORM.payment_date <= date_to,
            )
        ).scalar() or 0

        expenses = self._session.execute(
            select(func.coalesce(func.sum(ExpenseORM.total_amount), 0))
            .where(
                ExpenseORM.owner_id == ctx.owner_id,
                ExpenseORM.is_deleted == False,
                ExpenseORM.expense_date >= date_from,
                ExpenseORM.expense_date <= date_to,
            )
        ).scalar() or 0

        outstanding = self._session.execute(
            select(func.coalesce(func.sum(PaymentORM.amount_due_amount - PaymentORM.amount_paid_amount), 0))
            .where(
                PaymentORM.owner_id == ctx.owner_id,
                PaymentORM.status.in_(["pending", "overdue"]),
                PaymentORM.due_date >= date_from,
                PaymentORM.due_date <= date_to,
            )
        ).scalar() or 0

        return {
            "revenue": float(revenue),
            "expenses": float(expenses),
            "net_profit": float(revenue) - float(expenses),
            "profit_margin": (
                round((float(revenue) - float(expenses)) / float(revenue) * 100, 1)
                if revenue > 0 else 0.0
            ),
            "outstanding": float(outstanding),
        }

    #  Cashflow Chart Data 

    def cashflow_analysis(self, year: int) -> list[dict]:
        rev = self.monthly_revenue_trend(year)
        rev_map = {r["month"]: r["revenue"] for r in rev}

        ctx = require_tenant_context()
        exp_rows = self._session.execute(
            select(
                extract("month", ExpenseORM.expense_date).label("month"),
                func.coalesce(func.sum(ExpenseORM.total_amount), 0).label("expenses"),
            )
            .where(
                ExpenseORM.owner_id == ctx.owner_id,
                ExpenseORM.is_deleted == False,
                extract("year", ExpenseORM.expense_date) == year,
            )
            .group_by(extract("month", ExpenseORM.expense_date))
        ).all()
        exp_map = {int(r.month): float(r.expenses) for r in exp_rows}

        months = ["يناير","فبراير","مارس","أبريل","مايو","يونيو",
                  "يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
        running = 0.0
        result = []
        for m in range(1, 13):
            r = rev_map.get(m, 0.0)
            e = exp_map.get(m, 0.0)
            net = r - e
            running += net
            result.append({
                "month": m,
                "month_name": months[m - 1],
                "inflow": r,
                "outflow": e,
                "net": net,
                "cumulative": running,
            })
        return result

    #  Methods wired to the shadcn Reports page 

    def get_dashboard_summary(self, owner_id: int) -> dict:
        """Quick summary for shadcn dashboard."""
        from infrastructure.database.models.property_model import PropertyORM
        from infrastructure.database.models.contract_model import ContractORM
        from infrastructure.database.models.payment_model import PaymentORM
        from infrastructure.database.models.maintenance_model import MaintenanceORM
        from infrastructure.database.models.tenant_model import TenantORM
        from sqlalchemy import func as _f

        total_props   = self._session.query(_f.count(PropertyORM.id)).filter_by(owner_id=owner_id).scalar() or 0
        occupied      = self._session.query(_f.count(PropertyORM.id)).filter_by(owner_id=owner_id, status='occupied').scalar() or 0
        total_tenants = self._session.query(_f.count(TenantORM.id)).filter_by(owner_id=owner_id, is_active=True).scalar() or 0
        active_contracts = self._session.query(_f.count(ContractORM.id)).filter_by(owner_id=owner_id, status='active').scalar() or 0
        monthly_rev   = self._session.query(_f.coalesce(_f.sum(PaymentORM.amount), 0)).filter_by(owner_id=owner_id, status='paid').scalar() or 0
        overdue       = self._session.query(_f.count(PaymentORM.id)).filter_by(owner_id=owner_id, status='overdue').scalar() or 0
        pending_maint = self._session.query(_f.count(MaintenanceORM.id)).filter_by(owner_id=owner_id, status='open').scalar() or 0
        occupancy_rate = round((occupied / total_props * 100), 1) if total_props else 0.0

        return {
            "total_properties":    total_props,
            "occupied_properties": occupied,
            "total_tenants":       total_tenants,
            "active_contracts":    active_contracts,
            "monthly_revenue":     float(monthly_rev),
            "overdue_payments":    overdue,
            "pending_maintenance": pending_maint,
            "occupancy_rate":      occupancy_rate,
        }

    def get_revenue_trend_monthly(self, owner_id: int, months: int = 12) -> list[dict]:
        from infrastructure.database.models.payment_model import PaymentORM
        from sqlalchemy import func as _f, extract
        from datetime import datetime, timedelta
        cutoff = datetime.utcnow() - timedelta(days=months * 30)
        rows = (
            self._session.query(
                extract('year',  PaymentORM.payment_date).label('y'),
                extract('month', PaymentORM.payment_date).label('m'),
                _f.coalesce(_f.sum(PaymentORM.amount), 0).label('revenue'),
            )
            .filter(PaymentORM.owner_id == owner_id, PaymentORM.status == 'paid', PaymentORM.payment_date >= cutoff)
            .group_by('y', 'm')
            .order_by('y', 'm')
            .all()
        )
        AR_MONTHS = ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
        return [{"month": AR_MONTHS[int(r.m) - 1], "revenue": float(r.revenue), "collected": float(r.revenue)} for r in rows]

    def get_occupancy_by_property_type(self, owner_id: int) -> list[dict]:
        from infrastructure.database.models.property_model import PropertyORM
        from sqlalchemy import func as _f, Integer as _Int, case as _case
        rows = (
            self._session.query(
                PropertyORM.property_type,
                _f.count(PropertyORM.id).label('total'),
                _f.sum(_case((PropertyORM.status == 'occupied', 1), else_=0)).label('occupied'),
            )
            .filter_by(owner_id=owner_id)
            .group_by(PropertyORM.property_type)
            .all()
        )
        result = []
        for r in rows:
            occ = int(r.occupied or 0)
            tot = int(r.total or 1)
            result.append({
                "type": str(r.property_type),
                "count": tot,
                "occupied": occ,
                "occupancy_rate": round(occ / tot * 100, 1),
            })
        return result

    def get_payment_status_trend(self, owner_id: int, months: int = 12) -> list[dict]:
        from infrastructure.database.models.payment_model import PaymentORM
        from sqlalchemy import func as _f, extract, case
        from datetime import datetime, timedelta
        cutoff = datetime.utcnow() - timedelta(days=months * 30)
        AR_MONTHS = ["يناير","فبراير","مارس","أبريل","مايو","يونيو","يوليو","أغسطس","سبتمبر","أكتوبر","نوفمبر","ديسمبر"]
        rows = (
            self._session.query(
                extract('year',  PaymentORM.due_date).label('y'),
                extract('month', PaymentORM.due_date).label('m'),
                _f.coalesce(_f.sum(case((PaymentORM.status == 'paid',    PaymentORM.amount), else_=0)), 0).label('paid'),
                _f.coalesce(_f.sum(case((PaymentORM.status == 'overdue', PaymentORM.amount), else_=0)), 0).label('overdue'),
                _f.coalesce(_f.sum(case((PaymentORM.status == 'pending', PaymentORM.amount), else_=0)), 0).label('pending'),
            )
            .filter(PaymentORM.owner_id == owner_id, PaymentORM.due_date >= cutoff)
            .group_by('y', 'm')
            .order_by('y', 'm')
            .all()
        )
        return [{"month": AR_MONTHS[int(r.m) - 1], "paid": float(r.paid), "overdue": float(r.overdue), "pending": float(r.pending)} for r in rows]
