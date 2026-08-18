"""
presentation/web/routers/api_v1/dashboard_api.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
ملخص لوحة التحكم للتطبيق المحمول.
يستخدم AnalyticsService الموجود — لا منطق جديد.
"""
from __future__ import annotations
from fastapi import APIRouter, Request
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/dashboard", tags=[" Mobile Dashboard"])


@router.get("/summary", summary="ملخص لوحة التحكم")
async def dashboard_summary(request: Request):
    """KPIs مجمّعة للشاشة الرئيسية في التطبيق."""
    await get_current_mobile_user(request)  # auth check
    container = request.app.state.container
    svc = container.analytics_service

    try:
        props   = svc.get_property_statistics()
        tenants = svc.get_tenant_statistics()
        finance = svc.get_financial_statistics()
        maint   = svc.get_maintenance_statistics()
    except Exception:
        # fallback to zeros if analytics not ready
        props = tenants = finance = maint = {}

    return {
        "total_properties":         props.get("total", 0),
        "occupied_properties":      props.get("occupied", 0),
        "available_properties":     props.get("available", 0),
        "maintenance_properties":   props.get("under_maintenance", 0),
        "occupancy_rate":           props.get("occupancy_rate", 0.0),
        "total_active_tenants":     tenants.get("active_count", 0),
        "active_contracts":         tenants.get("active_contracts", 0),
        "expiring_contracts":       tenants.get("expiring_30_days", 0),
        "total_monthly_revenue":    finance.get("total_monthly_revenue", 0.0),
        "total_annual_revenue":     finance.get("total_annual_revenue", 0.0),
        "collected_this_month":     finance.get("collected_this_month", 0.0),
        "pending_this_month":       finance.get("pending_this_month", 0.0),
        "overdue_amount":           finance.get("overdue_amount", 0.0),
        "overdue_count":            finance.get("overdue_count", 0),
        "collection_rate":          finance.get("collection_rate", 0.0),
        "open_maintenance_requests":maint.get("open_count", 0),
        "urgent_maintenance_requests": maint.get("urgent_count", 0),
    }


@router.get("/stats", summary="إحصائيات الـ shadcn dashboard")
async def dashboard_stats(request: Request):
    """
    Same data as /summary but in the format expected by the shadcn frontend
    (DashboardStats interface in web-ui-shadcn/src/lib/api.ts).
    """
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        return container.analytics_service.get_dashboard_summary(user.id)
    except Exception:
        return {
            "total_properties": 0, "occupied_properties": 0,
            "total_tenants": 0, "active_contracts": 0,
            "monthly_revenue": 0.0, "overdue_payments": 0,
            "pending_maintenance": 0, "occupancy_rate": 0.0,
        }
