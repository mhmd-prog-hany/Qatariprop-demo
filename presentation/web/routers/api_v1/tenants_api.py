"""
presentation/web/routers/api_v1/tenants_api.py
ADDITIVE — يستخدم TenantService الموجود.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/tenants", tags=[" Mobile Tenants"])


def _dt(d): return d.isoformat() if d else None


def _serialize(t) -> dict:
    return {
        "id":                     t.id,
        "first_name":             t.first_name,
        "last_name":              t.last_name,
        "first_name_ar":          getattr(t, "first_name_ar", None),
        "last_name_ar":           getattr(t, "last_name_ar", None),
        "email":                  t.email,
        "phone":                  getattr(t, "phone", None),
        "whatsapp_number":        getattr(t, "whatsapp_number", None),
        "national_id":            getattr(t, "national_id", None),
        "passport_number":        getattr(t, "passport_number", None),
        "nationality":            getattr(t, "nationality", None),
        "date_of_birth":          _dt(getattr(t, "date_of_birth", None)),
        "emergency_contact_name": getattr(t, "emergency_contact_name", None),
        "emergency_contact_phone":getattr(t, "emergency_contact_phone", None),
        "notes":                  getattr(t, "notes", None),
        "is_active":              getattr(t, "is_active", True),
        "created_at":             _dt(getattr(t, "created_at", None)),
    }


@router.get("", summary="قائمة المستأجرين")
async def list_tenants(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    q: Optional[str] = None,
):
    user = await get_current_mobile_user(request)
    container = request.app.state.container
    tenants, total = container.tenant_service.list_tenants(current_user=user)
    start = (page - 1) * page_size
    paged = list(tenants)[start:start + page_size]
    return {
        "items":     [_serialize(t) for t in paged],
        "total":     total,
        "page":      page,
        "page_size": page_size,
    }


@router.get("/{tenant_id}", summary="تفاصيل مستأجر")
async def get_tenant(tenant_id: int, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    t = container.tenant_repository.get_by_id(tenant_id)
    if t is None:
        raise HTTPException(status_code=404, detail="المستأجر غير موجود")
    return _serialize(t)
