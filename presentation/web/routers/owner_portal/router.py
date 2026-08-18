"""
presentation/web/routers/owner_portal/router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Dedicated Owner Portal — enterprise-grade property owner experience.

Route prefix: /owner-portal
All routes are scoped to users with role=OWNER or role=ADMIN.

بوابة المالك المخصصة — تجربة مالك العقار على مستوى المؤسسة.
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from domain.models.enums import UserRole
from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent.parent / "templates"))

router = APIRouter(prefix="/owner-portal", tags=["owner-portal"])


def _require_owner(current_user, request: Request):
    """Guard: redirect if not owner or admin."""
    if isinstance(current_user, RedirectResponse):
        return current_user
    if current_user.role not in (UserRole.OWNER, UserRole.ADMIN):
        return RedirectResponse(url="/dashboard", status_code=303)
    return None


@router.get("/api/dashboard", response_class=JSONResponse)
async def api_owner_dashboard(
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    guard = _require_owner(current_user, None)
    if guard:
        return JSONResponse({"error": "forbidden"}, status_code=403)

    prop_stats = container.property_service.get_statistics(current_user)
    properties, _ = container.property_service.list_properties(current_user, page=1, page_size=8)
    prop_dtos = [container.property_service.to_response_dto(p) for p in properties]

    today = date.today()
    monthly_revenue = container.payment_repository.get_monthly_revenue(today.year)
    active_contracts, _ = container.contract_repository.get_all(status="active", page=1, page_size=100)
    expiring_contracts = [c for c in active_contracts if c.end_date and (c.end_date - today).days <= 60]
    overdue = container.payment_repository.get_overdue()
    open_requests, _ = container.maintenance_repository.get_all(status="open", page=1, page_size=100)

    revenue_data = []
    for i in range(5, -1, -1):
        m_date = today.replace(day=1) - timedelta(days=i * 30)
        revenue_data.append({"month": m_date.strftime("%b %Y"), "amount": float(monthly_revenue.get(m_date.month, 0))})

    total_props = int(prop_stats.get("total", 0))
    occupied = int(prop_stats.get("occupied", 0))
    occupancy_rate = round((occupied / total_props * 100) if total_props > 0 else 0, 1)

    return JSONResponse({
        "stats": {
            "total_properties": total_props, "occupied": occupied,
            "occupancy_rate": occupancy_rate,
            "annual_revenue": sum(float(v) for v in monthly_revenue.values()),
            "expiring_contracts": len(expiring_contracts),
            "overdue_payments": len(overdue),
            "open_maintenance": len(list(open_requests)),
        },
        "revenue_chart": revenue_data,
        "properties": [
            {**dto.model_dump(mode="json"), "monthly_rent": dto.monthly_rent_amount}
            for dto in prop_dtos
        ],
    })


# 
# Dashboard
# 

@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse)
async def owner_dashboard(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Owner portal main dashboard — revenue, occupancy, KPIs."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    # Property statistics
    prop_stats = container.property_service.get_statistics(current_user)
    properties, _ = container.property_service.list_properties(
        current_user, page=1, page_size=100
    )
    prop_dtos = [container.property_service.to_response_dto(p) for p in properties]

    # Payment / financial data
    today = date.today()
    year = today.year
    monthly_revenue = container.payment_repository.get_monthly_revenue(year)

    # Contracts
    active_contracts, _ = container.contract_repository.get_all(
        status="active", page=1, page_size=100
    )
    expiring_contracts = [
        c for c in active_contracts
        if c.end_date and (c.end_date - today).days <= 60
    ]

    # Payments overdue
    overdue = container.payment_repository.get_overdue()

    # Maintenance
    open_requests, _ = container.maintenance_repository.get_all(
        status="open", page=1, page_size=100
    )

    # Revenue chart data (last 6 months)
    revenue_data = []
    for i in range(5, -1, -1):
        m_date = today.replace(day=1) - timedelta(days=i * 30)
        month_num = m_date.month
        revenue_data.append({
            "month": m_date.strftime("%b %Y"),
            "amount": float(monthly_revenue.get(month_num, 0)),
        })

    # Total annual revenue
    annual_revenue = sum(monthly_revenue.values())

    # Occupancy rate
    total_props = int(prop_stats.get("total", 0))
    occupied = int(prop_stats.get("occupied", 0))
    occupancy_rate = round((occupied / total_props * 100) if total_props > 0 else 0, 1)

    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/dashboard.html",
        {
            "user": current_user,
            "prop_stats": prop_stats,
            "properties": prop_dtos[:8],
            "monthly_revenue": monthly_revenue,
            "revenue_chart_data": revenue_data,
            "annual_revenue": annual_revenue,
            "occupancy_rate": occupancy_rate,
            "expiring_contracts": expiring_contracts,
            "overdue_payments": overdue,
            "open_maintenance": list(open_requests),
            "today": today,
        },
    )


# 
# Properties
# 

@router.get("/properties", response_class=HTMLResponse)
async def owner_properties(
    request: Request,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Owner view of all their properties with status and tenant info."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    properties, total = container.property_service.list_properties(
        current_user, page=page, page_size=20
    )
    prop_dtos = [container.property_service.to_response_dto(p) for p in properties]

    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/properties.html",
        {
            "user": current_user,
            "properties": prop_dtos,
            "total": total,
            "page": page,
            "page_size": 20,
        },
    )


@router.get("/properties/{property_id}", response_class=HTMLResponse)
async def owner_property_detail(
    request: Request,
    property_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Detailed view of a single property for the owner."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    prop = container.property_service.get_property(property_id, current_user)
    if not prop:
        return RedirectResponse(url="/owner-portal/properties", status_code=303)

    prop_dto = container.property_service.to_response_dto(prop)

    # Contracts for this property
    contracts, _ = container.contract_repository.get_all(
        property_id=property_id, page=1, page_size=20
    )
    # Payments for this property
    payments, _ = container.payment_repository.get_all(
        property_id=property_id, page=1, page_size=20
    )
    # Maintenance
    maintenance, _ = container.maintenance_repository.get_all(
        property_id=property_id, page=1, page_size=10
    )

    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/property_detail.html",
        {
            "user": current_user,
            "property": prop_dto,
            "contracts": contracts,
            "payments": payments,
            "maintenance": list(maintenance),
        },
    )


# 
# Tenants
# 

@router.get("/tenants", response_class=HTMLResponse)
async def owner_tenants(
    request: Request,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Owner view of all tenants."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    tenants, total = container.tenant_service.list_tenants(
        current_user, page=page, page_size=20
    )

    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/tenants.html",
        {
            "user": current_user,
            "tenants": tenants,
            "total": total,
            "page": page,
            "page_size": 20,
        },
    )


# 
# Financial Reports
# 

@router.get("/financials", response_class=HTMLResponse)
async def owner_financials(
    request: Request,
    year: int = 0,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Owner financial report — monthly/annual revenue and expenses."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    if not year:
        year = date.today().year

    monthly_revenue = container.payment_repository.get_monthly_revenue(year)
    report = container.report_service.financial_summary(
        date_from=date(year, 1, 1),
        date_to=date(year, 12, 31),
        owner_id=current_user.id,
    )

    # Build monthly breakdown
    month_names = [
        "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو",
        "يوليو", "أغسطس", "سبتمبر", "أكتوبر", "نوفمبر", "ديسمبر",
    ]
    monthly_data = [
        {
            "month_num": i,
            "month_name": month_names[i - 1],
            "revenue": float(monthly_revenue.get(i, 0)),
        }
        for i in range(1, 13)
    ]
    annual_total = sum(monthly_revenue.values())

    # Overdue payments
    overdue = container.payment_repository.get_overdue()
    overdue_amount = sum(float(p.amount_due.amount) for p in overdue)

    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/financials.html",
        {
            "user": current_user,
            "year": year,
            "monthly_data": monthly_data,
            "annual_total": annual_total,
            "overdue_payments": overdue,
            "overdue_amount": overdue_amount,
            "report": report,
            "today": date.today(),
            "available_years": list(range(date.today().year, date.today().year - 5, -1)),
        },
    )


@router.get("/financials/payments", response_class=HTMLResponse)
async def owner_payments(
    request: Request,
    page: int = 1,
    status: str = "",
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Owner view of all payment records."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    filters = {}
    if status:
        filters["status"] = status

    payments, total = container.payment_repository.get_all(
        page=page, page_size=25, **filters
    )

    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/payments.html",
        {
            "user": current_user,
            "payments": payments,
            "total": total,
            "page": page,
            "page_size": 25,
            "status_filter": status,
        },
    )


# 
# Maintenance
# 

@router.get("/maintenance", response_class=HTMLResponse)
async def owner_maintenance(
    request: Request,
    page: int = 1,
    status: str = "",
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Owner view of all maintenance requests."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    filters = {}
    if status:
        filters["status"] = status

    requests, total = container.maintenance_repository.get_all(
        page=page, page_size=20, **filters
    )

    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/maintenance.html",
        {
            "user": current_user,
            "maintenance_requests": list(requests),
            "total": total,
            "page": page,
            "page_size": 20,
            "status_filter": status,
        },
    )


# 
# Contracts
# 

@router.get("/contracts", response_class=HTMLResponse)
async def owner_contracts(
    request: Request,
    page: int = 1,
    status: str = "",
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Owner view of all rental contracts."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    filters = {}
    if status:
        filters["status"] = status

    contracts, total = container.contract_repository.get_all(
        page=page, page_size=20, **filters
    )

    today = date.today()
    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/contracts.html",
        {
            "user": current_user,
            "contracts": contracts,
            "total": total,
            "page": page,
            "page_size": 20,
            "status_filter": status,
            "today": today,
        },
    )


# 
# Profile
# 

@router.get("/profile", response_class=HTMLResponse)
async def owner_profile(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Owner profile settings page."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    return TEMPLATES.TemplateResponse(
        request,
        "owner_portal/profile.html",
        {"user": current_user, "success": request.query_params.get("success")},
    )


@router.post("/profile", response_class=HTMLResponse)
async def owner_profile_update(
    request: Request,
    full_name: str = Form(...),
    phone: str = Form(default=""),
    preferred_language: str = Form(default="ar"),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Update owner profile."""
    guard = _require_owner(current_user, request)
    if guard:
        return guard

    try:
        current_user.full_name = full_name.strip()
        current_user.phone = phone.strip()
        current_user.preferred_language = preferred_language
        container.user_repository.save(current_user)
        return RedirectResponse(url="/owner-portal/profile?success=1", status_code=303)
    except Exception as e:
        return TEMPLATES.TemplateResponse(
            request,
            "owner_portal/profile.html",
            {"user": current_user, "error": str(e)},
        )
