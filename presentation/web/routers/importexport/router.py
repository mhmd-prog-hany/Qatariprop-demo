"""presentation/web/routers/importexport/router.py"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from presentation.web.deps import get_container, get_current_user
from infrastructure.container import Container

TEMPLATES_DIR = Path(__file__).parent.parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))
router = APIRouter(prefix="/import-export", tags=["import-export"])

ENTITY_LABELS = {
    "properties": "عقارات",
    "tenants": "مستأجرين",
    "expenses": "مصروفات",
}


@router.get("/api/jobs")
async def api_list_jobs(
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    page: int = 1,
):
    if hasattr(current_user, "headers"):
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    from fastapi.responses import JSONResponse
    jobs, total = container.bulk_import_service.list_jobs(page=page, page_size=20)
    return JSONResponse({
        "items": [
            {
                "id": j.id,
                "entity_type": j.entity_type,
                "entity_label": ENTITY_LABELS.get(j.entity_type, j.entity_type),
                "status": j.status,
                "file_name": getattr(j, "file_name", None),
                "total_rows": getattr(j, "total_rows", None),
                "success_count": getattr(j, "success_count", None),
                "error_count": getattr(j, "error_count", None),
                "created_at": j.created_at.isoformat() if getattr(j, "created_at", None) else None,
            }
            for j in jobs
        ],
        "total": total, "page": page,
        "entity_labels": ENTITY_LABELS,
    })


@router.get("/", response_class=HTMLResponse)
async def import_export_dashboard(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    page: int = 1,
):
    if hasattr(current_user, "headers"):
        return current_user
    jobs, total = container.bulk_import_service.list_jobs(page=page, page_size=20)
    return templates.TemplateResponse(request, "importexport/dashboard.html", {
        "request": request,
        "current_user": current_user,
        "jobs": jobs,
        "total": total,
        "page": page,
        "total_pages": max(1, (total + 19) // 20),
        "entity_labels": ENTITY_LABELS,
    })


@router.get("/import", response_class=HTMLResponse)
async def import_page(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    return templates.TemplateResponse(request, "importexport/import.html", {
        "request": request,
        "current_user": current_user,
        "entity_labels": ENTITY_LABELS,
    })


@router.post("/import/validate", response_class=Response)
async def import_validate(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    file: UploadFile = File(...),
    entity_type: str = "properties",
):
    if hasattr(current_user, "headers"):
        return current_user
    content = await file.read()
    result = container.bulk_import_service.validate_file(
        file_content=content,
        entity_type=entity_type,
        file_name=file.filename or "upload.xlsx",
    )
    return Response(content=json.dumps(result), media_type="application/json")


@router.post("/import/execute/{job_id}", response_class=Response)
async def import_execute(
    job_id: int,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    result = container.bulk_import_service.execute_import(job_id)
    return Response(content=json.dumps(result), media_type="application/json")


@router.get("/template/{entity_type}", response_class=Response)
async def download_template(
    entity_type: str,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    try:
        data = container.bulk_import_service.generate_template(entity_type)
    except ValueError as e:
        return Response(content=str(e), status_code=400)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f"attachment; filename=template-{entity_type}.xlsx"},
    )


#  Export endpoints 
@router.get("/export/properties", response_class=Response)
async def export_properties(
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    data = container.bulk_export_service.export_properties()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=properties.xlsx"},
    )


@router.get("/export/tenants", response_class=Response)
async def export_tenants(
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
):
    if hasattr(current_user, "headers"):
        return current_user
    data = container.bulk_export_service.export_tenants()
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=tenants.xlsx"},
    )


@router.get("/export/payments", response_class=Response)
async def export_payments(
    request: Request,
    current_user=Depends(get_current_user),
    container: Container = Depends(get_container),
    date_from: str = "",
    date_to: str = "",
):
    if hasattr(current_user, "headers"):
        return current_user
    df = date.fromisoformat(date_from) if date_from else None
    dt = date.fromisoformat(date_to) if date_to else None
    data = container.bulk_export_service.export_payments(df, dt)
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=payments.xlsx"},
    )
