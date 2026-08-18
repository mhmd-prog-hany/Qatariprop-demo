"""
presentation/web/routers/api_v1/properties_api.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
ADDITIVE — يستخدم PropertyService الموجود.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, HTTPException, Query, Request
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/properties", tags=[" Mobile Properties"])


def _money(m) -> Optional[dict]:
    if m is None: return None
    return {"amount": str(m.amount), "currency": str(m.currency)}

def _dt(d) -> Optional[str]:
    return d.isoformat() if d else None

def _enum(e) -> Optional[str]:
    return e.value if hasattr(e, "value") else (str(e) if e else None)

def _serialize(p) -> dict:
    return {
        "id":               p.id,
        "reference_code":   p.reference_code,
        "name":             p.name,
        "name_ar":          getattr(p, "name_ar", ""),
        "type":             _enum(getattr(p, "property_type", None)),
        "status":           _enum(p.status),
        "city":             p.city,
        "district":         getattr(p, "district", ""),
        "address":          getattr(p, "address", None),
        "monthly_rent":     _money(getattr(p, "monthly_rent", None)),
        "annual_rent":      _money(getattr(p, "annual_rent", None)),
        "security_deposit": _money(getattr(p, "security_deposit", None)),
        "bedrooms_count":   getattr(p, "bedrooms_count", None),
        "bathrooms_count":  getattr(p, "bathrooms_count", None),
        "area_m2":          getattr(p, "area_m2", None),
        "floor_number":     getattr(p, "floor_number", None),
        "furnishing_status":_enum(getattr(p, "furnishing_status", None)),
        "owner_id":         getattr(p, "owner_id", None),
        "owner_name":       getattr(p, "owner_name", None),
        "has_parking_space":getattr(p, "has_parking_space", None),
        "has_balcony":      getattr(p, "has_balcony", None),
        "description":      getattr(p, "description", None),
        "created_at":       _dt(getattr(p, "created_at", None)),
        "updated_at":       _dt(getattr(p, "updated_at", None)),
    }


@router.get("", summary="قائمة العقارات")
async def list_properties(
    request: Request,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status: Optional[str] = None,
    type: Optional[str] = None,
    city: Optional[str] = None,
    owner_id: Optional[int] = None,
    q: Optional[str] = None,
):
    await get_current_mobile_user(request)
    container = request.app.state.container
    items, total = container.property_service.list_properties(
        current_user=await get_current_mobile_user(request),
        status=status,
        property_type=type,
        city=city,
    )
    # apply pagination manually if service doesn't support it
    start = (page - 1) * page_size
    end   = start + page_size
    paged = items[start:end] if isinstance(items, list) else list(items)[start:end]
    return {
        "items":     [_serialize(p) for p in paged],
        "total":     total if isinstance(total, int) else len(list(items)),
        "page":      page,
        "page_size": page_size,
    }


@router.get("/ref/{reference_code}", summary="عقار بالرمز المرجعي")
async def get_by_ref(reference_code: str, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    props, _ = container.property_service.list_properties(
        current_user=await get_current_mobile_user(request)
    )
    for p in props:
        if p.reference_code == reference_code:
            return _serialize(p)
    raise HTTPException(status_code=404, detail="العقار غير موجود")


@router.get("/{property_id}", summary="تفاصيل عقار")
async def get_property(property_id: int, request: Request):
    await get_current_mobile_user(request)
    container = request.app.state.container
    p = container.property_repository.get_by_id(property_id)
    if p is None:
        raise HTTPException(status_code=404, detail="العقار غير موجود")
    return _serialize(p)
