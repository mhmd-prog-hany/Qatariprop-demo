"""
presentation/web/routers/visitor_management/router.py
=====================================================
Visitor Management Platform — Web Router
"""
from __future__ import annotations
from datetime import datetime
from pathlib import Path
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates
from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent.parent / "templates"))
router = APIRouter(prefix="/visitors", tags=["Visitor Management"])


@router.get("", response_class=HTMLResponse)
async def visitor_dashboard(
    request: Request,
    approval_status: str | None = None,
    visitor_type: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    svc = container.visitor_service
    items, total = svc.list_registrations(
        current_user.id,
        approval_status=approval_status,
        visitor_type=visitor_type,
        page=page,
    )
    analytics = svc.get_analytics(current_user.id, days=30)
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "visitor_management/dashboard.html", {
        "user": current_user,
        "visitors": items, "total": total,
        "page": page, "total_pages": total_pages,
        "analytics": analytics,
        "properties": props,
        "status_filter": approval_status,
        "type_filter": visitor_type,
    })


@router.post("/register", response_class=HTMLResponse)
async def register_visitor(
    request: Request,
    full_name: str = Form(...),
    visitor_type: str = Form("visitor"),
    property_id: int = Form(0),
    phone: str = Form(""),
    email: str = Form(""),
    company_name: str = Form(""),
    id_number: str = Form(""),
    purpose_of_visit: str = Form(""),
    scheduled_arrival: str = Form(""),
    scheduled_departure: str = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    kwargs: dict = dict(
        full_name=full_name, visitor_type=visitor_type,
        phone=phone or None, email=email or None,
        company_name=company_name or None,
        id_number=id_number or None,
        purpose_of_visit=purpose_of_visit,
        host_user_id=current_user.id,
    )
    if property_id:
        kwargs["property_id"] = property_id
    if scheduled_arrival:
        try:
            kwargs["scheduled_arrival"] = datetime.strptime(scheduled_arrival, "%Y-%m-%dT%H:%M")
        except Exception:
            pass
    if scheduled_departure:
        try:
            kwargs["scheduled_departure"] = datetime.strptime(scheduled_departure, "%Y-%m-%dT%H:%M")
        except Exception:
            pass
    container.visitor_service.register_visitor(current_user.id, property_id if property_id else None, **kwargs)
    return RedirectResponse("/visitors", status_code=303)


def _visitor_to_dict(v) -> dict:
    return {
        "id": v.id,
        "full_name": v.full_name,
        "visitor_type": v.visitor_type,
        "phone": getattr(v, "phone", None),
        "company_name": getattr(v, "company_name", None),
        "purpose_of_visit": getattr(v, "purpose_of_visit", None),
        "approval_status": getattr(v, "approval_status", None),
        "checked_in_at": v.checked_in_at.isoformat() if getattr(v, "checked_in_at", None) else None,
        "checked_out_at": v.checked_out_at.isoformat() if getattr(v, "checked_out_at", None) else None,
        "scheduled_arrival": v.scheduled_arrival.isoformat() if getattr(v, "scheduled_arrival", None) else None,
        "property_id": getattr(v, "property_id", None),
    }


@router.get("/api/list", response_class=JSONResponse)
async def api_visitor_list(
    approval_status: str | None = None,
    visitor_type: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    svc = container.visitor_service
    items, total = svc.list_registrations(current_user.id, approval_status=approval_status, visitor_type=visitor_type, page=page)
    analytics = svc.get_analytics(current_user.id, days=30)
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    return JSONResponse({
        "items": [_visitor_to_dict(v) for v in items],
        "total": total, "page": page,
        "analytics": analytics if isinstance(analytics, dict) else {},
        "properties": [{"id": p.id, "name": p.name} for p in props],
    })


@router.post("/api/register", response_class=JSONResponse)
async def api_register_visitor(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    property_id = body.get("property_id") or None
    kwargs: dict = dict(
        full_name=body.get("full_name", ""), visitor_type=body.get("visitor_type", "visitor"),
        phone=body.get("phone") or None, email=body.get("email") or None,
        company_name=body.get("company_name") or None,
        purpose_of_visit=body.get("purpose_of_visit", ""),
        host_user_id=current_user.id,
    )
    if property_id:
        kwargs["property_id"] = property_id
    v = container.visitor_service.register_visitor(current_user.id, property_id, **kwargs)
    return JSONResponse(_visitor_to_dict(v))


@router.post("/api/{visitor_id}/approve", response_class=JSONResponse)
async def api_approve_visitor(visitor_id: int, container: Container = Depends(get_container), current_user=Depends(get_current_user)):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    v = container.visitor_service.approve_visitor(current_user.id, visitor_id, approved_by_id=current_user.id)
    return JSONResponse(_visitor_to_dict(v) if v else {"error": "not found"})


@router.post("/api/{visitor_id}/reject", response_class=JSONResponse)
async def api_reject_visitor(visitor_id: int, container: Container = Depends(get_container), current_user=Depends(get_current_user)):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    v = container.visitor_service.reject_visitor(current_user.id, visitor_id)
    return JSONResponse(_visitor_to_dict(v) if v else {"error": "not found"})


@router.post("/api/{visitor_id}/checkin", response_class=JSONResponse)
async def api_checkin_visitor(visitor_id: int, container: Container = Depends(get_container), current_user=Depends(get_current_user)):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    v = container.visitor_service.check_in(current_user.id, visitor_id, verified_by_id=current_user.id)
    return JSONResponse(_visitor_to_dict(v) if v else {"error": "not found"})


@router.post("/api/{visitor_id}/checkout", response_class=JSONResponse)
async def api_checkout_visitor(visitor_id: int, container: Container = Depends(get_container), current_user=Depends(get_current_user)):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    v = container.visitor_service.check_out(current_user.id, visitor_id, verified_by_id=current_user.id)
    return JSONResponse(_visitor_to_dict(v) if v else {"error": "not found"})


@router.get("/{visitor_id}", response_class=HTMLResponse)
async def visitor_detail(
    request: Request, visitor_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    svc = container.visitor_service
    reg = svc.get_registration(current_user.id, visitor_id)
    if not reg:
        return RedirectResponse("/visitors", status_code=303)
    passes = svc.get_active_passes(current_user.id, visitor_id)
    logs = svc.get_check_logs(current_user.id, visitor_id)
    return TEMPLATES.TemplateResponse(request, "visitor_management/detail.html", {
        "user": current_user, "visitor": reg, "passes": passes, "logs": logs,
    })


@router.post("/{visitor_id}/approve", response_class=HTMLResponse)
async def approve_visitor(
    request: Request, visitor_id: int,
    valid_hours: int = Form(8),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    container.visitor_service.approve_visitor(
        current_user.id, visitor_id, current_user.id, valid_hours=valid_hours
    )
    return RedirectResponse(f"/visitors/{visitor_id}", status_code=303)


@router.post("/{visitor_id}/reject", response_class=HTMLResponse)
async def reject_visitor(
    request: Request, visitor_id: int,
    reason: str = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    container.visitor_service.reject_visitor(current_user.id, visitor_id, reason=reason)
    return RedirectResponse(f"/visitors/{visitor_id}", status_code=303)


@router.post("/{visitor_id}/checkin", response_class=HTMLResponse)
async def check_in(
    request: Request, visitor_id: int,
    checkpoint: str = Form("main_entrance"),
    notes: str = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    container.visitor_service.check_in(
        current_user.id, visitor_id,
        checkpoint=checkpoint, verified_by_id=current_user.id, notes=notes,
    )
    return RedirectResponse(f"/visitors/{visitor_id}", status_code=303)


@router.post("/{visitor_id}/checkout", response_class=HTMLResponse)
async def check_out(
    request: Request, visitor_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    container.visitor_service.check_out(current_user.id, visitor_id, verified_by_id=current_user.id)
    return RedirectResponse(f"/visitors/{visitor_id}", status_code=303)


@router.get("/pass/{pass_id}/qr", response_class=Response)
async def get_pass_qr(
    pass_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return Response(status_code=401)
    from infrastructure.database.models.enterprise_expansion_models import VisitorAccessPassORM
    p = container.session.query(VisitorAccessPassORM).filter_by(
        id=pass_id, owner_id=current_user.id
    ).first()
    if not p or not p.qr_data:
        return Response(status_code=404)
    img_bytes = container.visitor_service.generate_qr_image_bytes(p.qr_data)
    return Response(content=img_bytes, media_type="image/png")
