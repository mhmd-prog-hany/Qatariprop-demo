"""
presentation/web/routers/dashboard.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Dashboard route — summary stats.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user

TEMPLATES_DIR = str(Path(__file__).parent.parent / "templates")
from fastapi.templating import Jinja2Templates  # noqa: E402

TEMPLATES = Jinja2Templates(directory=TEMPLATES_DIR)

router = APIRouter(tags=["dashboard"])


@router.get("/dashboard", response_class=HTMLResponse)
async def dashboard(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    prop_stats  = container.property_service.get_statistics(current_user)
    props, _    = container.property_service.list_properties(current_user, page=1, page_size=5)
    prop_dtos   = [container.property_service.to_response_dto(p) for p in props]

    return TEMPLATES.TemplateResponse(request, "dashboard/index.html", {
        "user":         current_user,
        "prop_stats":   prop_stats,
        "recent_props": prop_dtos})
