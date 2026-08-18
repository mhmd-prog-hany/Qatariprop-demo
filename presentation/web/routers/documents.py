"""
presentation/web/routers/documents.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Document Management System — FastAPI routes.

Endpoints:
  GET  /documents                — document vault browser
  POST /documents/upload         — file upload (multipart)
  GET  /documents/{id}           — document metadata + preview
  GET  /documents/{id}/download  — serve file bytes
  GET  /documents/{id}/thumbnail — serve thumbnail
  POST /documents/{id}/update    — update metadata
  POST /documents/{id}/delete    — soft-delete

  GET  /documents/entity/{type}/{id} — documents for an entity (HTMX partial)
"""
from __future__ import annotations

import logging
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.templating import Jinja2Templates

from application.services.document_service import (
    CATEGORY_LABEL_MAP,
    VALID_CATEGORIES,
    DocumentUploadRequest,
)
from domain.exceptions import DocumentNotFoundError
from infrastructure.container import Container
from infrastructure.storage import StorageValidationError
from presentation.web.deps import get_container, get_current_user

logger = logging.getLogger(__name__)

TEMPLATES = Jinja2Templates(
    directory=str(Path(__file__).parent.parent / "templates")
)

router = APIRouter(prefix="/documents", tags=["documents"])


def _is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


# ---------------------------------------------------------------------------
# Document Vault Browser
# ---------------------------------------------------------------------------

@router.get("/api/list", response_class=JSONResponse)
async def api_list_documents(
    category: str | None = None,
    entity_type: str | None = None,
    search: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    docs, total = container.document_service.list_documents(
        current_user=current_user, category=category, entity_type=entity_type,
        search=search, page=page, page_size=24,
    )
    stats = container.document_service.get_storage_stats(current_user)
    return JSONResponse({
        "items": [
            {
                "id": d.id,
                "file_name": d.file_name,
                "category": d.category,
                "category_label": CATEGORY_LABEL_MAP.get(d.category, d.category),
                "entity_type": d.entity_type,
                "entity_id": d.entity_id,
                "file_size": d.file_size,
                "mime_type": d.mime_type,
                "created_at": d.created_at.isoformat() if d.created_at else None,
            }
            for d in docs
        ],
        "total": total,
        "page": page,
        "stats": stats if isinstance(stats, dict) else {},
        "categories": list(VALID_CATEGORIES),
        "category_labels": CATEGORY_LABEL_MAP,
    })


@router.get("", response_class=HTMLResponse)
async def document_vault(
    request: Request,
    category: str | None = None,
    entity_type: str | None = None,
    search: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    docs, total = container.document_service.list_documents(
        current_user=current_user,
        category=category,
        entity_type=entity_type,
        search=search,
        page=page,
        page_size=24,
    )
    stats = container.document_service.get_storage_stats(current_user)
    total_pages = max(1, (total + 23) // 24)

    ctx = {
        "user":             current_user,
        "documents":        docs,
        "total":            total,
        "page":             page,
        "total_pages":      total_pages,
        "stats":            stats,
        "filter_category":  category,
        "filter_entity":    entity_type,
        "filter_search":    search,
        "categories":       VALID_CATEGORIES,
        "category_labels":  CATEGORY_LABEL_MAP,
    }

    if _is_htmx(request):
        return TEMPLATES.TemplateResponse(request, "documents/_grid.html", ctx)
    return TEMPLATES.TemplateResponse(request, "documents/vault.html", ctx)


# ---------------------------------------------------------------------------
# Upload
# ---------------------------------------------------------------------------

@router.post("/upload")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    category: str = Form("general"),
    entity_type: str | None = Form(None),
    entity_id: int | None = Form(None),
    description: str = Form(""),
    tags: str = Form(""),
    is_private: bool = Form(False),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        raw_bytes = await file.read()
        upload_req = DocumentUploadRequest(
            file_data         = raw_bytes,
            original_filename = file.filename or "upload",
            category          = category,
            entity_type       = entity_type or None,
            entity_id         = entity_id,
            description       = description,
            tags              = tags,
            is_private        = is_private,
            upload_ip         = request.client.host if request.client else "",
            user_agent        = request.headers.get("User-Agent", ""),
        )
        doc_dto = container.document_service.upload(upload_req, current_user)

        if _is_htmx(request):
            return TEMPLATES.TemplateResponse(
                request,
                "documents/_upload_success.html",
                {"doc": doc_dto, "user": current_user},
            )

        # Determine redirect destination
        if entity_type and entity_id:
            redirect_url = f"/{entity_type}s/{entity_id}"
        else:
            redirect_url = "/documents"
        return RedirectResponse(url=redirect_url, status_code=303)

    except StorageValidationError as exc:
        if _is_htmx(request):
            return TEMPLATES.TemplateResponse(
                request,
                "documents/_upload_error.html",
                {"error": str(exc), "user": current_user},
                status_code=422,
            )
        return RedirectResponse(url="/documents?error=upload_failed", status_code=303)

    except Exception as exc:
        logger.error("Upload failed: %s", exc, exc_info=True)
        if _is_htmx(request):
            return TEMPLATES.TemplateResponse(
                request,
                "documents/_upload_error.html",
                {"error": "Upload failed. Please try again.", "user": current_user},
                status_code=500,
            )
        return RedirectResponse(url="/documents?error=server_error", status_code=303)


# ---------------------------------------------------------------------------
# Download / Serve File
# ---------------------------------------------------------------------------

@router.get("/{doc_id}/download")
async def download_document(
    doc_id: int,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        doc = container.document_service.get_document(doc_id, current_user)
        raw = container.document_service.read_file_bytes(doc)

        content_type = doc.mime_type or "application/octet-stream"
        filename = doc.original_name

        return Response(
            content     = raw,
            media_type  = content_type,
            headers     = {
                "Content-Disposition": f'attachment; filename="{filename}"',
                "Content-Length":       str(len(raw)),
                "Cache-Control":        "private, max-age=3600",
            },
        )
    except DocumentNotFoundError:
        return Response(status_code=404)
    except FileNotFoundError:
        return Response(status_code=404)


# ---------------------------------------------------------------------------
# Serve / Inline View
# ---------------------------------------------------------------------------

@router.get("/{doc_id}/view")
async def view_document_inline(
    doc_id: int,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Serve the file inline (for PDF viewer, image lightbox)."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        doc = container.document_service.get_document(doc_id, current_user)
        raw = container.document_service.read_file_bytes(doc)
        content_type = doc.mime_type or "application/octet-stream"

        return Response(
            content    = raw,
            media_type = content_type,
            headers    = {
                "Content-Disposition": f'inline; filename="{doc.original_name}"',
                "Cache-Control":       "private, max-age=1800",
            },
        )
    except (DocumentNotFoundError, FileNotFoundError):
        return Response(status_code=404)


# ---------------------------------------------------------------------------
# Thumbnail
# ---------------------------------------------------------------------------

@router.get("/{doc_id}/thumbnail")
async def get_thumbnail(
    doc_id: int,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        doc = container.document_service.get_document(doc_id, current_user)
        if not doc.thumbnail_path:
            return Response(status_code=404)

        from infrastructure.storage import get_storage_backend
        storage = get_storage_backend()
        raw = storage.read(doc.thumbnail_path)

        return Response(
            content    = raw,
            media_type = "image/jpeg",
            headers    = {"Cache-Control": "private, max-age=86400"},
        )
    except (DocumentNotFoundError, FileNotFoundError):
        return Response(status_code=404)


# ---------------------------------------------------------------------------
# Entity Documents Partial (HTMX)
# ---------------------------------------------------------------------------

@router.get("/entity/{entity_type}/{entity_id}", response_class=HTMLResponse)
async def entity_documents(
    entity_type: str,
    entity_id: int,
    request: Request,
    category: str | None = None,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Return the document panel partial for embedding in entity detail pages."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    docs = container.document_service.list_for_entity(
        entity_type  = entity_type,
        entity_id    = entity_id,
        current_user = current_user,
        category     = category,
    )

    ctx = {
        "user":        current_user,
        "documents":   docs,
        "entity_type": entity_type,
        "entity_id":   entity_id,
        "category":    category,
    }
    return TEMPLATES.TemplateResponse(request, "documents/_entity_panel.html", ctx)


# ---------------------------------------------------------------------------
# Update Metadata
# ---------------------------------------------------------------------------

@router.post("/{doc_id}/update")
async def update_document(
    doc_id: int,
    request: Request,
    description: str = Form(""),
    tags: str = Form(""),
    category: str = Form("general"),
    is_private: bool = Form(False),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        container.document_service.update_metadata(
            doc_id       = doc_id,
            current_user = current_user,
            description  = description,
            tags         = tags,
            category     = category,
            is_private   = is_private,
        )
    except DocumentNotFoundError:
        pass

    return RedirectResponse(url="/documents", status_code=303)


# ---------------------------------------------------------------------------
# Delete
# ---------------------------------------------------------------------------

@router.post("/{doc_id}/delete")
async def delete_document(
    doc_id: int,
    request: Request,
    entity_type: str | None = Form(None),
    entity_id: int | None = Form(None),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    try:
        container.document_service.delete_document(doc_id, current_user)
    except DocumentNotFoundError:
        pass

    if _is_htmx(request):
        return Response(status_code=200)

    if entity_type and entity_id:
        return RedirectResponse(url=f"/{entity_type}s/{entity_id}", status_code=303)
    return RedirectResponse(url="/documents", status_code=303)
