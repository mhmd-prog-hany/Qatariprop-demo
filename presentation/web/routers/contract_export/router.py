"""presentation/web/routers/contract_export/router.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
تصدير العقود بصيغة PDF رسمي لتقديمه يدويًا لصك (SAK).

يستبدل تكامل إيجار السابق — نظرًا لعدم وجود API حكومي قطري عام باسم "إيجار"،
تم تحويل الوظيفة لتصدير PDF رسمي يقدمه المستخدم بنفسه لمكتب صك.

Endpoints:
  GET  /contract-export/                  — صفحة قائمة العقود القابلة للتصدير
  GET  /contract-export/{contract_id}     — صفحة تصدير عقد واحد
  GET  /contract-export/{contract_id}/pdf — تنزيل PDF مباشرة
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from presentation.web.deps import get_container, get_current_user
from infrastructure.container import Container

TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
router = APIRouter(prefix="/contract-export", tags=["contract_export"])


@router.get("/", response_class=HTMLResponse)
async def contract_export_list(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    page: int = 1,
):
    """قائمة بجميع العقود مع زر تصدير PDF لكل منها."""
    if hasattr(current_user, "headers"):
        return current_user

    contracts, total = container.contract_repository.get_all(
        owner_id=current_user.id,
        page=page,
        page_size=20,
    )

    return templates.TemplateResponse(request, "contract_export/list.html", {
        "request": request,
        "current_user": current_user,
        "contracts": contracts,
        "total": total,
        "page": page,
        "total_pages": max(1, (total + 19) // 20),
    })


@router.get("/{contract_id:int}", response_class=HTMLResponse)
async def contract_export_detail(
    contract_id: int,
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    """صفحة معاينة العقد قبل الطباعة مع تعليمات تقديمه لصك."""
    if hasattr(current_user, "headers"):
        return current_user

    contract = container.contract_repository.get_by_id(contract_id)
    if not contract or contract.owner_id != current_user.id:
        return RedirectResponse("/contract-export/", status_code=303)

    return templates.TemplateResponse(request, "contract_export/detail.html", {
        "request": request,
        "current_user": current_user,
        "contract": contract,
        "pdf_url": f"/pdf/contract/{contract_id}",
        "download_url": f"/pdf/contract/{contract_id}?download=true",
    })
