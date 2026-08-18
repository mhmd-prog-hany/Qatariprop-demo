"""
presentation/web/routers/properties.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Property CRUD routes — full page + HTMX partial responses.
"""
from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from application.dto import PropertyCreateDTO, PropertyUpdateDTO
from domain.exceptions import AuthorizationError, BusinessRuleViolationError, PropertyNotFoundError
from domain.models.enums import FurnishingStatus, PropertyStatus, PropertyType
from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))

router = APIRouter(prefix="/properties", tags=["properties"])


def _is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


# ---------------------------------------------------------------------------
# List
# ---------------------------------------------------------------------------

@router.get("", response_class=HTMLResponse)
async def list_properties(
    request: Request,
    status: str | None = None,
    property_type: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    props, total = container.property_service.list_properties(
        current_user,
        status=status,
        property_type=property_type,
        page=page,
        page_size=12,
    )
    dtos        = [container.property_service.to_response_dto(p) for p in props]
    total_pages = max(1, (total + 11) // 12)

    ctx = {
        "user":          current_user,
        "properties":    dtos,
        "total":         total,
        "page":          page,
        "total_pages":   total_pages,
        "filter_status": status,
        "filter_type":   property_type,
        "prop_types":    PropertyType,
        "prop_statuses": PropertyStatus,
    }

    if _is_htmx(request):
        return TEMPLATES.TemplateResponse(request, "properties/_table.html", ctx)

    return TEMPLATES.TemplateResponse(request, "properties/list.html", ctx)


# ---------------------------------------------------------------------------
# Create
# ---------------------------------------------------------------------------

@router.get("/new", response_class=HTMLResponse)
async def new_property_form(
    request: Request,
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    return TEMPLATES.TemplateResponse(request, "properties/form.html", {
        "user":        current_user,
        "property":    None,
        "prop_types":  PropertyType,
        "furnishings": FurnishingStatus,
        "errors":      {},
    })


@router.post("/new")
async def create_property(
    request: Request,
    name:              str   = Form(...),
    name_ar:           str   = Form(""),
    property_type:     str   = Form(...),
    owner_id:          int   = Form(...),
    monthly_rent:      Decimal = Form(...),
    security_deposit:  Decimal = Form(Decimal("0")),
    currency:          str     = Form("QAR"),
    street:            str     = Form(...),
    zone:              str     = Form(""),
    city:              str     = Form("Doha"),
    country:           str     = Form("Qatar"),
    bedrooms:          int     = Form(0),
    bathrooms:         int     = Form(0),
    area_sqm:          Decimal = Form(Decimal("0")),
    furnishing_status: str     = Form("unfurnished"),
    year_built:        int     = Form(None),
    description:       str     = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        dto = PropertyCreateDTO(
            name=name,
            name_ar=name_ar,
            property_type=PropertyType(property_type),
            owner_id=owner_id,
            monthly_rent=monthly_rent,
            security_deposit=security_deposit,
            currency=currency,
            street=street,
            zone=zone,
            city=city,
            country=country,
            bedrooms=bedrooms,
            bathrooms=bathrooms,
            area_sqm=area_sqm,
            year_built=year_built,
            furnishing_status=FurnishingStatus(furnishing_status),
            description=description,
        )
        prop = container.property_service.create_property(dto, current_user)
        return RedirectResponse(url=f"/properties/{prop.id}", status_code=303)
    except (AuthorizationError, ValueError) as exc:
        return TEMPLATES.TemplateResponse(request, "properties/form.html", {
            "user":        current_user,
            "property":    None,
            "prop_types":  PropertyType,
            "furnishings": FurnishingStatus,
            "errors":      {"general": str(exc)},
        }, status_code=422)


# ---------------------------------------------------------------------------
# Detail
# ---------------------------------------------------------------------------

@router.get("/{property_id}", response_class=HTMLResponse)
async def property_detail(
    request: Request,
    property_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        prop = container.property_service.get_property(property_id, current_user)
        dto  = container.property_service.to_response_dto(prop)
        return TEMPLATES.TemplateResponse(request, "properties/detail.html", {
            "user":     current_user,
            "property": dto,
            "prop_obj": prop})
    except PropertyNotFoundError:
        return TEMPLATES.TemplateResponse(request, "errors/404.html", status_code=404)


# ---------------------------------------------------------------------------
# Edit
# ---------------------------------------------------------------------------

@router.get("/{property_id}/edit", response_class=HTMLResponse)
async def edit_property_form(
    request: Request,
    property_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        prop = container.property_service.get_property(property_id, current_user)
        dto  = container.property_service.to_response_dto(prop)
        return TEMPLATES.TemplateResponse(request, "properties/form.html", {
            "user":        current_user,
            "property":    dto,
            "prop_obj":    prop,
            "prop_types":  PropertyType,
            "furnishings": FurnishingStatus,
            "errors":      {},
        })
    except PropertyNotFoundError:
        return TEMPLATES.TemplateResponse(request, "errors/404.html", status_code=404)


@router.post("/{property_id}/edit")
async def update_property(
    request: Request,
    property_id: int,
    name:              str     = Form(None),
    monthly_rent:      Decimal = Form(None),
    security_deposit:  Decimal = Form(None),
    bedrooms:          int     = Form(None),
    bathrooms:         int     = Form(None),
    area_sqm:          Decimal = Form(None),
    status:            str     = Form(None),
    description:       str     = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        dto = PropertyUpdateDTO(
            name=name,
            monthly_rent=monthly_rent,
            security_deposit=security_deposit,
            bedrooms=bedrooms,
            bathrooms=bathrooms,
            area_sqm=area_sqm,
            status=PropertyStatus(status) if status else None,
            description=description or None,
        )
        container.property_service.update_property(property_id, dto, current_user)
        return RedirectResponse(url=f"/properties/{property_id}", status_code=303)
    except (AuthorizationError, ValueError) as exc:
        prop     = container.property_service.get_property(property_id, current_user)
        dto_resp = container.property_service.to_response_dto(prop)
        return TEMPLATES.TemplateResponse(request, "properties/form.html", {
            "user":        current_user,
            "property":    dto_resp,
            "prop_types":  PropertyType,
            "furnishings": FurnishingStatus,
            "errors":      {"general": str(exc)},
        }, status_code=422)


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

@router.delete("/{property_id}")
async def delete_property(
    request: Request,
    property_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        container.property_service.delete_property(property_id, current_user)
        return HTMLResponse(content="", status_code=200)
    except (PropertyNotFoundError, AuthorizationError, BusinessRuleViolationError) as exc:
        return HTMLResponse(content=f'<div class="text-red-600 text-sm p-2">{exc}</div>', status_code=422)
