"""
presentation/web/routers/maintenance_ops/router.py
===================================================
Maintenance Operations Center — Web Router
"""
from __future__ import annotations
from decimal import Decimal
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent.parent / "templates"))
router = APIRouter(prefix="/maintenance-ops", tags=["Maintenance Ops"])


def _redir(u):
    return u if isinstance(u, RedirectResponse) else None


#  Dashboard 

@router.get("", response_class=HTMLResponse)
async def ops_dashboard(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    svc = container.maintenance_ops_service
    kpis = svc.get_dashboard_kpis(current_user.id)
    open_wos, _ = svc.list_work_orders(current_user.id, status="open", page_size=10)
    overdue_pm = svc.get_upcoming_schedule(current_user.id, days=0)  # past due
    upcoming_pm = svc.get_upcoming_schedule(current_user.id, days=14)
    return TEMPLATES.TemplateResponse(request, "maintenance_ops/dashboard.html", {
        "user": current_user, "kpis": kpis, "open_wos": open_wos,
        "overdue_pm": overdue_pm, "upcoming_pm": upcoming_pm,
    })


#  Work Orders 

@router.get("/work-orders", response_class=HTMLResponse)
async def work_orders_list(
    request: Request, status: str | None = None, page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    svc = container.maintenance_ops_service
    items, total = svc.list_work_orders(current_user.id, status=status, page=page)
    techs, _ = svc.list_technicians(current_user.id)
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "maintenance_ops/work_orders.html", {
        "user": current_user, "work_orders": items, "total": total,
        "page": page, "total_pages": total_pages,
        "status_filter": status, "technicians": techs, "properties": props,
    })


@router.post("/work-orders/new", response_class=HTMLResponse)
async def create_work_order(
    request: Request,
    property_id: int = Form(0),
    title: str = Form(...),
    description: str = Form(""),
    work_type: str = Form("corrective"),
    priority: str = Form("medium"),
    assigned_technician_id: int = Form(0),
    estimated_cost_qar: float = Form(0),
    scheduled_date: str = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    kwargs: dict = dict(
        title=title, description=description, work_type=work_type, priority=priority,
        requested_by_id=current_user.id,
    )
    if property_id:
        kwargs["property_id"] = property_id
    if assigned_technician_id:
        kwargs["assigned_technician_id"] = assigned_technician_id
    if estimated_cost_qar:
        kwargs["estimated_cost_qar"] = Decimal(str(estimated_cost_qar))
    if scheduled_date:
        try:
            kwargs["scheduled_date"] = datetime.strptime(scheduled_date, "%Y-%m-%d")
        except Exception:
            pass
    container.maintenance_ops_service.create_work_order(current_user.id, **kwargs)
    return RedirectResponse("/maintenance-ops/work-orders", status_code=303)


@router.get("/work-orders/{wo_id}", response_class=HTMLResponse)
async def work_order_detail(
    request: Request, wo_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    svc = container.maintenance_ops_service
    wo = svc.get_work_order(current_user.id, wo_id)
    if not wo:
        return RedirectResponse("/maintenance-ops/work-orders", status_code=303)
    techs, _ = svc.list_technicians(current_user.id)
    return TEMPLATES.TemplateResponse(request, "maintenance_ops/work_order_detail.html", {
        "user": current_user, "wo": wo, "technicians": techs,
    })


@router.post("/work-orders/{wo_id}/status", response_class=HTMLResponse)
async def update_wo_status(
    request: Request, wo_id: int,
    new_status: str = Form(...),
    notes: str = Form(""),
    actual_cost: float = Form(0),
    rating: int = Form(0),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    container.maintenance_ops_service.update_work_order_status(
        current_user.id, wo_id, new_status,
        notes=notes,
        actual_cost=Decimal(str(actual_cost)) if actual_cost else None,
        rating=rating if rating else None,
    )
    return RedirectResponse(f"/maintenance-ops/work-orders/{wo_id}", status_code=303)


@router.post("/work-orders/{wo_id}/assign", response_class=HTMLResponse)
async def assign_technician(
    request: Request, wo_id: int,
    technician_id: int = Form(...),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    container.maintenance_ops_service.assign_technician(current_user.id, wo_id, technician_id)
    return RedirectResponse(f"/maintenance-ops/work-orders/{wo_id}", status_code=303)


#  Preventive Schedules 

@router.get("/schedules", response_class=HTMLResponse)
async def schedules_list(
    request: Request, page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    svc = container.maintenance_ops_service
    items, total = svc.list_schedules(current_user.id, page=page)
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    techs, _ = svc.list_technicians(current_user.id)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "maintenance_ops/schedules.html", {
        "user": current_user, "schedules": items, "total": total,
        "page": page, "total_pages": total_pages,
        "properties": props, "technicians": techs,
    })


@router.post("/schedules/new", response_class=HTMLResponse)
async def create_schedule(
    request: Request,
    schedule_name: str = Form(...),
    category: str = Form("general"),
    property_id: int = Form(0),
    frequency: str = Form("monthly"),
    description: str = Form(""),
    assigned_technician_id: int = Form(0),
    estimated_cost_qar: float = Form(0),
    compliance_required: bool = Form(False),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    kwargs: dict = dict(
        schedule_name=schedule_name, category=category, frequency=frequency,
        description=description, compliance_required=compliance_required,
    )
    if property_id:
        kwargs["property_id"] = property_id
    if assigned_technician_id:
        kwargs["assigned_technician_id"] = assigned_technician_id
    if estimated_cost_qar:
        kwargs["estimated_cost_qar"] = Decimal(str(estimated_cost_qar))
    container.maintenance_ops_service.create_schedule(current_user.id, **kwargs)
    return RedirectResponse("/maintenance-ops/schedules", status_code=303)


@router.post("/schedules/{sched_id}/performed", response_class=HTMLResponse)
async def mark_performed(
    request: Request, sched_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    container.maintenance_ops_service.mark_schedule_performed(current_user.id, sched_id)
    return RedirectResponse("/maintenance-ops/schedules", status_code=303)


#  Technicians 

@router.get("/technicians", response_class=HTMLResponse)
async def technicians_list(
    request: Request, page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    items, total = container.maintenance_ops_service.list_technicians(current_user.id, page=page)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "maintenance_ops/technicians.html", {
        "user": current_user, "technicians": items, "total": total,
        "page": page, "total_pages": total_pages,
    })


@router.post("/technicians/new", response_class=HTMLResponse)
async def create_technician(
    request: Request,
    full_name: str = Form(...),
    specialization: str = Form("general"),
    phone: str = Form(""),
    email: str = Form(""),
    max_concurrent_jobs: int = Form(5),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    container.maintenance_ops_service.create_technician(
        current_user.id,
        full_name=full_name, specialization=specialization,
        phone=phone or None, email=email or None,
        max_concurrent_jobs=max_concurrent_jobs,
    )
    return RedirectResponse("/maintenance-ops/technicians", status_code=303)


#  Calendar (JSON for frontend) 

@router.get("/calendar", response_class=HTMLResponse)
async def calendar_view(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    return TEMPLATES.TemplateResponse(request, "maintenance_ops/calendar.html", {
        "user": current_user,
    })


@router.get("/calendar/events", response_class=JSONResponse)
async def calendar_events_api(
    start: str, end: str,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse([], status_code=401)
    try:
        s = datetime.fromisoformat(start.replace("Z", ""))
        e = datetime.fromisoformat(end.replace("Z", ""))
    except Exception:
        from datetime import timedelta
        s = datetime.now()
        e = s + timedelta(days=30)
    events = container.maintenance_ops_service.get_calendar_events(current_user.id, s, e)
    return JSONResponse(events)


#  Assets 

@router.get("/assets", response_class=HTMLResponse)
async def assets_list(
    request: Request, page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    items, total = container.maintenance_ops_service.list_assets(current_user.id, page=page)
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "maintenance_ops/assets.html", {
        "user": current_user, "assets": items, "total": total,
        "page": page, "total_pages": total_pages, "properties": props,
    })


@router.post("/assets/new", response_class=HTMLResponse)
async def create_asset(
    request: Request,
    asset_name: str = Form(...),
    category: str = Form("general"),
    property_id: int = Form(0),
    manufacturer: str = Form(""),
    model_number: str = Form(""),
    serial_number: str = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if (r := _redir(current_user)): return r
    import secrets, string
    code = "ASSET-" + "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))
    kwargs: dict = dict(
        asset_name=asset_name, category=category, asset_code=code,
        manufacturer=manufacturer or None,
        model_number=model_number or None,
        serial_number=serial_number or None,
    )
    if property_id:
        kwargs["property_id"] = property_id
    container.maintenance_ops_service.create_asset(current_user.id, **kwargs)
    return RedirectResponse("/maintenance-ops/assets", status_code=303)
