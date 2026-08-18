"""
presentation/web/routers/api_v1/analytics_api.py
ADDITIVE — يستخدم AnalyticsService الموجود.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Query, Request
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/analytics", tags=[" Mobile Analytics"])


@router.get("/kpis", summary="مؤشرات الأداء الرئيسية")
async def get_kpis(request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        return container.analytics_service.get_kpi_summary()
    except Exception:
        return {}


@router.get("/revenue", summary="بيانات الإيرادات")
async def get_revenue(
    request: Request,
    period: str = Query("monthly"),
    year: Optional[int] = None,
):
    await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        data = container.analytics_service.get_revenue_trend(
            period=period, year=year
        )
        return {"period": period, "series": data}
    except Exception:
        return {"period": period, "series": []}


@router.get("/occupancy", summary="بيانات الإشغال")
async def get_occupancy(
    request: Request,
    months: int = Query(12, ge=1, le=24),
):
    await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        data = container.analytics_service.get_occupancy_trend(months=months)
        return {"months": months, "series": data}
    except Exception:
        return {"months": months, "series": []}


@router.get("/summary", summary="ملخص التحليلات")
async def get_analytics_summary(request: Request):
    from infrastructure.security.jwt_auth import get_current_mobile_user
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        return container.analytics_service.get_dashboard_summary(user.id)
    except Exception:
        return {}


@router.get("/revenue-trend", summary="اتجاه الإيرادات")
async def get_revenue_trend_v2(request: Request, months: int = Query(12, ge=1, le=24)):
    from infrastructure.security.jwt_auth import get_current_mobile_user
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        return container.analytics_service.get_revenue_trend_monthly(user.id, months)
    except Exception:
        return []


@router.get("/occupancy-by-type", summary="الإشغال حسب النوع")
async def get_occupancy_by_type(request: Request):
    from infrastructure.security.jwt_auth import get_current_mobile_user
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        return container.analytics_service.get_occupancy_by_property_type(user.id)
    except Exception:
        return []


@router.get("/payment-status", summary="حالة المدفوعات الشهرية")
async def get_payment_status_trend(request: Request, months: int = Query(12, ge=1, le=24)):
    from infrastructure.security.jwt_auth import get_current_mobile_user
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    try:
        return container.analytics_service.get_payment_status_trend(user.id, months)
    except Exception:
        return []
