"""Classic web settings page."""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from infrastructure.security.saas_security import csrf_token_for
from presentation.web.deps import get_current_user


TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))
TEMPLATES.env.globals["csrf_token_for"] = csrf_token_for

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_class=HTMLResponse)
@router.get("/", response_class=HTMLResponse, include_in_schema=False)
async def settings_page(
    request: Request,
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    return TEMPLATES.TemplateResponse(
        request,
        "settings/index.html",
        {
            "current_user": current_user,
            "company": None,
        },
    )
