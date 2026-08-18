"""
presentation/web/routers/maintenance.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Maintenance request routes.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from domain.models.enums import MaintenanceStatus
from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))

router = APIRouter(prefix="/maintenance", tags=["maintenance"])


@router.get("", response_class=HTMLResponse)
async def list_maintenance(
    request: Request,
    status: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        requests, total = container.maintenance_service.list_requests(
            current_user,
            status=status,
            page=page,
            page_size=15,
        )
    except Exception:
        requests, total = [], 0

    total_pages = max(1, (total + 14) // 15)
    return TEMPLATES.TemplateResponse(request, "maintenance/list.html", {
        "user":           current_user,
        "maint_requests": requests,
        "total":          total,
        "page":           page,
        "total_pages":    total_pages,
        "filter_status":  status,
        "statuses":       MaintenanceStatus})
