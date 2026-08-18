"""
presentation/web/routers/tenants.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Tenant list & detail routes.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))

router = APIRouter(prefix="/tenants", tags=["tenants"])


@router.get("", response_class=HTMLResponse)
async def list_tenants(
    request: Request,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        tenants, total = container.tenant_service.list_tenants(current_user, page=page, page_size=15)
    except Exception:
        tenants, total = [], 0

    total_pages = max(1, (total + 14) // 15)
    return TEMPLATES.TemplateResponse(request, "tenants/list.html", {
        "user":        current_user,
        "tenants":     tenants,
        "total":       total,
        "page":        page,
        "total_pages": total_pages})


@router.get("/{tenant_id}", response_class=HTMLResponse)
async def tenant_detail(
    request: Request,
    tenant_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    from domain.exceptions import TenantNotFoundError
    try:
        tenant = container.tenant_service.get_tenant(tenant_id, current_user)
        return TEMPLATES.TemplateResponse(request, "tenants/detail.html", {
            "user":    current_user,
            "tenant":  tenant})
    except TenantNotFoundError:
        return TEMPLATES.TemplateResponse(request, "errors/404.html", status_code=404)
    except Exception:
        return TEMPLATES.TemplateResponse(request, "errors/404.html", status_code=404)
