"""
presentation/web/routers/enterprise/white_label_router.py
=========================================================
White Label Platform REST API — branding, domains, themes.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from infrastructure.container import Container
from infrastructure.enterprise.white_label.white_label_service import WhiteLabelService
from presentation.web.deps import get_container, get_current_user, require_authenticated_user

router = APIRouter(prefix="/enterprise/white-label", tags=["Enterprise: White Label"])


class BrandUpdateRequest(BaseModel):
    brand_name: Optional[str] = None
    brand_name_ar: Optional[str] = None
    tagline: Optional[str] = None
    tagline_ar: Optional[str] = None
    logo_light_url: Optional[str] = None
    logo_dark_url: Optional[str] = None
    logo_icon_url: Optional[str] = None
    favicon_url: Optional[str] = None
    color_primary: Optional[str] = None
    color_secondary: Optional[str] = None
    color_accent: Optional[str] = None
    color_background: Optional[str] = None
    color_surface: Optional[str] = None
    color_text_primary: Optional[str] = None
    color_text_secondary: Optional[str] = None
    color_border: Optional[str] = None
    color_error: Optional[str] = None
    color_success: Optional[str] = None
    color_warning: Optional[str] = None
    font_heading: Optional[str] = None
    font_body: Optional[str] = None
    font_arabic: Optional[str] = None
    company_legal_name: Optional[str] = None
    company_legal_name_ar: Optional[str] = None
    footer_text: Optional[str] = None
    copyright_text: Optional[str] = None
    email_from_name: Optional[str] = None
    email_from_address: Optional[str] = None
    email_header_color: Optional[str] = None
    email_footer_text: Optional[str] = None
    pdf_header_html: Optional[str] = None
    pdf_footer_html: Optional[str] = None
    custom_css: Optional[str] = None


class AddDomainRequest(BaseModel):
    domain: str
    domain_type: str = "subdomain"
    is_primary: bool = False


class CreateThemeRequest(BaseModel):
    theme_name: str
    theme_type: str = "light"
    css_variables: dict = {}


@router.get("/{company_id}/brand")
async def get_brand(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    brand = svc.get_brand_as_dict(company_id)
    if brand is None:
        raise HTTPException(status_code=404, detail="No brand configured for this company.")
    return brand


@router.put("/{company_id}/brand")
async def update_brand(
    company_id: int,
    req: BrandUpdateRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    data = {k: v for k, v in req.model_dump().items() if v is not None}
    return svc.create_or_update_brand(company_id, data)


@router.get("/{company_id}/brand/css")
async def get_brand_css(
    company_id: int,
    container: Container = Depends(get_container),
):
    """Return compiled CSS variable bundle. No auth — public for browser injection."""
    from fastapi.responses import Response
    svc = WhiteLabelService(container.session)
    css = svc.generate_css_bundle(company_id)
    return Response(content=css, media_type="text/css")


@router.get("/{company_id}/domains")
async def list_domains(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    return svc.list_domains(company_id)


@router.post("/{company_id}/domains", status_code=status.HTTP_201_CREATED)
async def add_domain(
    company_id: int,
    req: AddDomainRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    result = svc.add_domain(company_id, req.domain, req.domain_type, req.is_primary)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.post("/{company_id}/domains/{domain_id}/verify")
async def verify_domain(
    company_id: int,
    domain_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    result = svc.verify_domain(domain_id, company_id)
    if not result.get("success"):
        raise HTTPException(status_code=400, detail=result.get("error"))
    return result


@router.delete("/{company_id}/domains/{domain_id}")
async def remove_domain(
    company_id: int,
    domain_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    if not svc.remove_domain(domain_id, company_id):
        raise HTTPException(status_code=404, detail="Domain not found.")
    return {"success": True}


@router.get("/{company_id}/themes")
async def list_themes(
    company_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    return svc.list_themes(company_id)


@router.post("/{company_id}/themes", status_code=status.HTTP_201_CREATED)
async def create_theme(
    company_id: int,
    req: CreateThemeRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    return svc.create_theme(company_id, req.theme_name, req.theme_type, req.css_variables)


@router.post("/{company_id}/themes/{theme_id}/activate")
async def activate_theme(
    company_id: int,
    theme_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = WhiteLabelService(container.session)
    if not svc.activate_theme(theme_id, company_id):
        raise HTTPException(status_code=404, detail="Theme not found.")
    return {"success": True}
