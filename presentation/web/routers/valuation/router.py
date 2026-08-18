"""
presentation/web/routers/valuation/router.py
=============================================
Property Valuation Intelligence Suite — Web Router
"""
from __future__ import annotations
from pathlib import Path
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent.parent / "templates"))
router = APIRouter(prefix="/valuation", tags=["Valuation"])


def _valuation_to_dict(v) -> dict:
    return {
        "id": v.id,
        "property_id": v.property_id,
        "valuation_purpose": v.valuation_purpose,
        "status": v.status,
        "estimated_value_qar": float(getattr(v, "estimated_value_qar", 0) or 0),
        "value_low_qar": float(getattr(v, "value_low_qar", 0) or 0),
        "value_high_qar": float(getattr(v, "value_high_qar", 0) or 0),
        "confidence_score": float(getattr(v, "confidence_score", 0) or 0),
        "method": getattr(v, "valuation_method", None) or getattr(v, "method", None),
        "created_at": v.created_at.isoformat() if getattr(v, "created_at", None) else None,
    }


@router.get("/api/list", response_class=JSONResponse)
async def api_list_valuations(
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    items, total = container.valuation_service.list_valuations(current_user.id, page=page)
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    return JSONResponse({
        "items": [_valuation_to_dict(v) for v in items],
        "total": total,
        "page": page,
        "properties": [{"id": p.id, "name": p.name} for p in props],
    })


@router.post("/api/new", response_class=JSONResponse)
async def api_new_valuation(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    property_id = body.get("property_id") or None
    valuation_purpose = body.get("valuation_purpose", "market")

    req = container.valuation_service.create_valuation(
        owner_id=current_user.id, property_id=property_id,
        valuation_purpose=valuation_purpose, requested_by_id=current_user.id,
    )
    prop = container.property_service.get_property(current_user, property_id) if property_id else None
    prop_details: dict = {}
    if prop:
        prop_details = {
            "name": prop.name, "district": prop.zone or "Doha", "type": prop.property_type,
            "bedrooms": prop.bedrooms, "bathrooms": prop.bathrooms,
            "area_sqm": float(prop.area_sqm or 0), "floor": prop.floor_number,
            "year_built": prop.year_built, "monthly_rent_qar": float(prop.monthly_rent_amount or 0),
            "amenities": {
                "pool": prop.has_pool, "gym": prop.has_gym, "elevator": prop.has_elevator,
                "balcony": prop.has_balcony, "garden": prop.has_garden, "parking": prop.parking_spaces,
            },
            "furnishing": prop.furnishing_status,
        }
    container.valuation_service.run_ai_valuation(current_user.id, req.id, prop_details, container.ai_platform_service)
    refreshed = container.valuation_service.get_valuation(current_user.id, req.id)
    if refreshed and refreshed.status == "failed":
        container.valuation_service.run_statistical_valuation(current_user.id, req.id, prop_details)
        refreshed = container.valuation_service.get_valuation(current_user.id, req.id)
    return JSONResponse(_valuation_to_dict(refreshed))


@router.get("/api/{valuation_id}", response_class=JSONResponse)
async def api_get_valuation(
    valuation_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    v = container.valuation_service.get_valuation(current_user.id, valuation_id)
    if not v:
        return JSONResponse({"error": "not found"}, status_code=404)
    return JSONResponse(_valuation_to_dict(v))


@router.get("", response_class=HTMLResponse)
async def valuation_list(
    request: Request, page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    items, total = container.valuation_service.list_valuations(current_user.id, page=page)
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "valuation/list.html", {
        "user": current_user, "valuations": items, "total": total,
        "page": page, "total_pages": total_pages, "properties": props,
    })


@router.post("/new", response_class=HTMLResponse)
async def new_valuation(
    request: Request,
    property_id: int = Form(0),
    valuation_purpose: str = Form("market"),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    req = container.valuation_service.create_valuation(
        owner_id=current_user.id,
        property_id=property_id if property_id else None,
        valuation_purpose=valuation_purpose,
        requested_by_id=current_user.id,
    )
    # Run AI valuation immediately
    prop = None
    if property_id:
        prop = container.property_service.get_property(current_user, property_id)
    prop_details: dict = {}
    if prop:
        prop_details = {
            "name": prop.name,
            "district": prop.zone or "Doha",
            "type": prop.property_type,
            "bedrooms": prop.bedrooms,
            "bathrooms": prop.bathrooms,
            "area_sqm": float(prop.area_sqm or 0),
            "floor": prop.floor_number,
            "year_built": prop.year_built,
            "monthly_rent_qar": float(prop.monthly_rent_amount or 0),
            "amenities": {
                "pool": prop.has_pool,
                "gym": prop.has_gym,
                "elevator": prop.has_elevator,
                "balcony": prop.has_balcony,
                "garden": prop.has_garden,
                "parking": prop.parking_spaces,
            },
            "furnishing": prop.furnishing_status,
        }
    container.valuation_service.run_ai_valuation(
        current_user.id, req.id, prop_details, container.ai_platform_service
    )
    # If AI failed → fall back to statistical algorithm automatically
    refreshed = container.valuation_service.get_valuation(current_user.id, req.id)
    if refreshed and refreshed.status == "failed":
        container.valuation_service.run_statistical_valuation(
            current_user.id, req.id, prop_details
        )
    return RedirectResponse(f"/valuation/{req.id}", status_code=303)


@router.get("/{valuation_id}", response_class=HTMLResponse)
async def valuation_detail(
    request: Request, valuation_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    val = container.valuation_service.get_valuation(current_user.id, valuation_id)
    if not val:
        return RedirectResponse("/valuation", status_code=303)
    history = []
    if val.property_id:
        history = container.valuation_service.get_property_history(current_user.id, val.property_id)
    return TEMPLATES.TemplateResponse(request, "valuation/detail.html", {
        "user": current_user, "val": val, "history": history,
    })
