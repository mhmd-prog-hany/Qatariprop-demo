"""
presentation/web/routers/api_v1/maintenance_api.py
ADDITIVE — يستخدم MaintenanceService الموجود.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/maintenance", tags=[" Mobile Maintenance"])


def _money(m):
    return {"amount": str(m.amount), "currency": str(m.currency)} if m else None
def _dt(d): return d.isoformat() if d else None
def _enum(e): return e.value if hasattr(e, "value") else (str(e) if e else None)


def _serialize(r) -> dict:
    return {
        "id":                       r.id,
        "ticket_number":            r.ticket_number,
        "property_id":              r.property_id,
        "property_name":            getattr(r, "property_name", None),
        "tenant_id":                r.tenant_id,
        "tenant_name":              getattr(r, "tenant_name", None),
        "category":                 _enum(r.category),
        "priority":                 _enum(r.priority),
        "status":                   _enum(r.status),
        "title":                    r.title,
        "description":              r.description,
        "assigned_to":              getattr(r, "assigned_to", None),
        "scheduled_date":           _dt(getattr(r, "scheduled_date", None)),
        "completed_date":           _dt(getattr(r, "completed_date", None)),
        "estimated_cost":           _money(getattr(r, "estimated_cost", None)),
        "actual_cost":              _money(getattr(r, "actual_cost", None)),
        "vendor_name":              getattr(r, "vendor_name", None),
        "resolution":               getattr(r, "resolution", None),
        "attachment_urls":          getattr(r, "attachment_urls", []),
        "tenant_presence_required": getattr(r, "tenant_presence_required", None),
        "created_at":               _dt(getattr(r, "created_at", None)),
        "updated_at":               _dt(getattr(r, "updated_at", None)),
    }


@router.get("", summary="قائمة طلبات الصيانة")
async def list_maintenance(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    priority: Optional[str] = None,
    property_id: Optional[int] = None,
):
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    requests_list, total = container.maintenance_service.list_requests(
        current_user=user,
        status=status,
    )
    start = (page - 1) * page_size
    paged = list(requests_list)[start:start + page_size]
    return {
        "items":     [_serialize(r) for r in paged],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.get("/{request_id}", summary="تفاصيل طلب صيانة")
async def get_request(request_id: int, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    r = container.maintenance_repository.get_by_id(request_id)
    if r is None:
        raise HTTPException(status_code=404, detail="الطلب غير موجود")
    return _serialize(r)


@router.post("", status_code=201, summary="إنشاء طلب صيانة جديد")
async def create_request(request: Request):
    user = await get_current_mobile_user(request)
    body = await request.json()
    container = request.app.state.container
    try:
        r = container.maintenance_service.create_request(
            current_user=user, **body
        )
        return _serialize(r)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/{request_id}/status", summary="تحديث حالة الطلب")
async def update_status(request_id: int, request: Request):
    user = await get_current_mobile_user(request)
    body = await request.json()
    container = request.app.state.container
    try:
        r = container.maintenance_service.update_request_status(
            request_id=request_id,
            new_status=body["status"],
            current_user=user,
            notes=body.get("notes"),
        )
        return _serialize(r)
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
