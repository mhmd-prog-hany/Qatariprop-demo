"""
presentation/web/routers/audit.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Audit Log viewer routes for QatariProp Enterprise.

Provides:
  GET  /audit           — paginated dashboard with filters
  GET  /audit/{id}      — single entry detail (HTMX drawer)
  GET  /audit/export    — CSV export
  GET  /audit/stats     — HTMX stats bar partial

سجل التدقيق — واجهة المشرف للاستعراض والتصفية والتصدير
"""
from __future__ import annotations

import csv
import io
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse
from fastapi.templating import Jinja2Templates
from pathlib import Path

from infrastructure.audit import get_audit_service
from infrastructure.container import Container
from presentation.web.deps import get_container, get_current_user
from domain.models.enums import UserRole

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))

router = APIRouter(prefix="/audit", tags=["audit"])


def _is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


def _require_admin_or_owner(current_user):
    """Audit log is accessible to admin and owner roles."""
    if hasattr(current_user, "role"):
        role = current_user.role
        if hasattr(role, "value"):
            role = role.value
        return role in (UserRole.ADMIN, UserRole.OWNER, "admin", "owner")
    return False


#  Helpers 

ACTION_CATEGORIES = [
    "PROPERTY", "TENANT", "PAYMENT", "CONTRACT",
    "MAINTENANCE", "AUTH", "DOCUMENT", "SYSTEM", "EXPORT",
]
SEVERITY_LEVELS = ["INFO", "WARNING", "CRITICAL"]
STATUS_VALUES = ["SUCCESS", "FAILURE", "PARTIAL"]


#  Routes 

def _record_to_dict(r) -> dict:
    return {
        "id": r.id,
        "action": r.action,
        "action_category": r.action_category,
        "severity": r.severity,
        "status": r.status,
        "module": getattr(r, "module", None),
        "resource_type": getattr(r, "resource_type", None),
        "resource_id": getattr(r, "resource_id", None),
        "description": getattr(r, "description", None) or getattr(r, "details", None),
        "actor_name": getattr(r, "actor_name", None) or getattr(r, "user_name", None),
        "ip_address": getattr(r, "ip_address", None),
        "created_at": r.created_at.isoformat() if getattr(r, "created_at", None) else None,
    }


@router.get("/api/list")
async def api_audit_list(
    action_category: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 30,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    from fastapi.responses import JSONResponse

    audit_svc = get_audit_service()
    is_admin = current_user.role in (UserRole.ADMIN, "admin") if hasattr(current_user, "role") else False
    records, total = audit_svc.query(
        container.session, owner_id=current_user.id,
        action_category=action_category or None, severity=severity or None,
        status=status or None, search=search or None,
        page=page, page_size=min(page_size, 100), is_admin=is_admin,
    )
    stats = audit_svc.get_stats(container.session, owner_id=current_user.id, is_admin=is_admin)
    return JSONResponse({
        "items": [_record_to_dict(r) for r in records],
        "total": total, "page": page,
        "stats": stats if isinstance(stats, dict) else {},
        "action_categories": ACTION_CATEGORIES,
        "severity_levels": SEVERITY_LEVELS,
        "status_values": STATUS_VALUES,
    })


@router.get("", response_class=HTMLResponse)
async def audit_list(
    request: Request,
    # Filters
    action_category: str | None = None,
    action: str | None = None,
    severity: str | None = None,
    status: str | None = None,
    module: str | None = None,
    resource_type: str | None = None,
    search: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    # Pagination
    page: int = 1,
    page_size: int = 30,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    audit_svc = get_audit_service()
    is_admin = current_user.role in (UserRole.ADMIN, "admin") if hasattr(current_user, "role") else False
    owner_id = current_user.id

    # Parse date filters
    df = _parse_date(date_from) if date_from else None
    dt = _parse_date(date_to, end_of_day=True) if date_to else None

    records, total = audit_svc.query(
        container.session,
        owner_id=owner_id,
        action_category=action_category or None,
        action=action or None,
        module=module or None,
        severity=severity or None,
        status=status or None,
        search=search or None,
        date_from=df,
        date_to=dt,
        page=page,
        page_size=min(page_size, 100),
        is_admin=is_admin,
    )

    stats = audit_svc.get_stats(container.session, owner_id=owner_id, is_admin=is_admin)
    total_pages = max(1, (total + page_size - 1) // page_size)

    ctx = {
        "request": request,
        "user": current_user,
        "records": records,
        # The classic table predates the enterprise audit model; expose the
        # names it renders while retaining the full records for newer UI code.
        "logs": [
            {
                "id": r.id,
                "created_at": getattr(r, "occurred_at", None),
                "username": getattr(r, "actor_username", None),
                "action": getattr(r, "action", None),
                "entity_type": getattr(r, "resource_type", None),
                "entity_id": getattr(r, "resource_id", None),
                "details": getattr(r, "description", None),
            }
            for r in records
        ],
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "stats": stats,
        "action_categories": ACTION_CATEGORIES,
        "severity_levels": SEVERITY_LEVELS,
        "status_values": STATUS_VALUES,
        "entity_types": ACTION_CATEGORIES,
        "entity_type": resource_type or "",
        "search": search or "",
        "date_from": date_from or "",
        "date_to": date_to or "",
        # Active filters (for UI state)
        "filters": {
            "action_category": action_category or "",
            "action": action or "",
            "severity": severity or "",
            "status": status or "",
            "module": module or "",
            "resource_type": resource_type or "",
            "search": search or "",
            "date_from": date_from or "",
            "date_to": date_to or "",
        },
    }

    if _is_htmx(request):
        return TEMPLATES.TemplateResponse(request, "audit/_table.html", ctx)

    return TEMPLATES.TemplateResponse(request, "audit/index.html", ctx)


@router.get("/export", response_class=StreamingResponse)
async def audit_export(
    request: Request,
    action_category: str | None = None,
    severity: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Export filtered audit log to CSV."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    audit_svc = get_audit_service()
    is_admin = current_user.role in (UserRole.ADMIN, "admin") if hasattr(current_user, "role") else False
    owner_id = current_user.id

    df = _parse_date(date_from) if date_from else None
    dt = _parse_date(date_to, end_of_day=True) if date_to else None

    records, _ = audit_svc.query(
        container.session,
        owner_id=owner_id,
        action_category=action_category or None,
        severity=severity or None,
        date_from=df,
        date_to=dt,
        page=1,
        page_size=10000,  # Export up to 10k rows
        is_admin=is_admin,
    )

    # Log the export itself
    audit_svc.log_from_request(
        request,
        current_user,
        action="EXPORT",
        action_category="SYSTEM",
        module="audit_router",
        description=f"Exported {len(records)} audit records to CSV",
        description_ar=f"تصدير {len(records)} سجل تدقيق إلى CSV",
        severity="INFO",
    )

    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "ID", "Occurred At", "Actor", "Role", "IP",
        "Action", "Category", "Module", "Severity", "Status",
        "Resource Type", "Resource ID", "Resource Label",
        "Description",
    ])
    for r in records:
        writer.writerow([
            r.id,
            r.occurred_at.strftime("%Y-%m-%d %H:%M:%S") if r.occurred_at else "",
            r.actor_username,
            r.actor_role,
            r.actor_ip,
            r.action,
            r.action_category,
            r.module,
            r.severity,
            r.status,
            r.resource_type or "",
            r.resource_id or "",
            r.resource_label or "",
            r.description or "",
        ])

    output.seek(0)
    filename = f"audit_export_{datetime.now(UTC).strftime('%Y%m%d_%H%M%S')}.csv"
    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/{audit_id:int}", response_class=HTMLResponse)
async def audit_detail(
    request: Request,
    audit_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """HTMX drawer for single audit entry detail with before/after diff."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    audit_svc = get_audit_service()
    record = audit_svc.get_by_id(container.session, audit_id)

    if not record:
        return HTMLResponse("<p>Record not found</p>", status_code=404)

    # Tenant isolation check
    is_admin = current_user.role in (UserRole.ADMIN, "admin") if hasattr(current_user, "role") else False
    if not is_admin and record.owner_id != current_user.id:
        return HTMLResponse("<p>Unauthorized</p>", status_code=403)

    ctx = {
        "request": request,
        "user": current_user,
        "record": record,
        "diff": _build_diff(record.before_snapshot, record.after_snapshot, record.changed_fields),
    }
    return TEMPLATES.TemplateResponse(request, "audit/_detail_drawer.html", ctx)


#  Helpers 

def _parse_date(date_str: str, end_of_day: bool = False) -> datetime | None:
    try:
        d = datetime.strptime(date_str.strip(), "%Y-%m-%d")
        if end_of_day:
            return d.replace(hour=23, minute=59, second=59)
        return d
    except (ValueError, AttributeError):
        return None


def _build_diff(
    before: dict | None,
    after: dict | None,
    changed_fields: list | None,
) -> list[dict]:
    """
    Build a structured diff list for the detail view.
    Each item: {field, before_val, after_val, changed}
    """
    if not before and not after:
        return []

    all_fields = changed_fields or sorted(
        set(list(before.keys() if before else []) + list(after.keys() if after else []))
    )
    diff = []
    for f in all_fields:
        bv = (before or {}).get(f, "—")
        av = (after or {}).get(f, "—")
        diff.append({
            "field": f,
            "before": bv,
            "after": av,
            "changed": bv != av,
        })
    return diff
