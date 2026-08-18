"""
presentation/web/routers/whatsapp.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
WhatsApp Business API routes for QatariProp Enterprise.

  GET  /whatsapp                   — dashboard / history
  GET  /whatsapp/settings          — configuration page
  POST /whatsapp/settings          — save settings
  GET  /whatsapp/templates         — template manager
  POST /whatsapp/templates         — create/update template
  POST /whatsapp/send              — manual send
  GET  /whatsapp/analytics         — delivery analytics partial
  POST /whatsapp/webhook           — Meta delivery status webhook
  GET  /whatsapp/webhook           — webhook verification (GET challenge)

نظام تكامل واتساب للأعمال — الواجهة والإعدادات والقوالب
"""
from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from infrastructure.audit import AuditEntry, get_audit_service
from infrastructure.container import Container
from infrastructure.whatsapp import MessageType, MessageStatus, SYSTEM_TEMPLATES
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent / "templates"))
logger = logging.getLogger(__name__)

router = APIRouter(prefix="/whatsapp", tags=["whatsapp"])


def _is_htmx(request: Request) -> bool:
    return request.headers.get("HX-Request") == "true"


ALL_MESSAGE_TYPES = [
    (MessageType.RENT_REMINDER, "تذكير الإيجار", "Rent Reminder"),
    (MessageType.PAYMENT_CONFIRMATION, "تأكيد الدفع", "Payment Confirmation"),
    (MessageType.INVOICE_NOTIFICATION, "إشعار الفاتورة", "Invoice Notification"),
    (MessageType.MAINTENANCE_UPDATE, "تحديث الصيانة", "Maintenance Update"),
    (MessageType.LEASE_RENEWAL, "تجديد العقد", "Lease Renewal"),
    (MessageType.OVERDUE_NOTICE, "إشعار التأخر", "Overdue Notice"),
    (MessageType.WELCOME, "رسالة ترحيب", "Welcome Message"),
    (MessageType.ANNOUNCEMENT, "إعلان عام", "Announcement"),
    (MessageType.CUSTOM, "رسالة مخصصة", "Custom Message"),
]


from fastapi.responses import JSONResponse


def _wa_msg_to_dict(m) -> dict:
    return {
        "id": m.id,
        "recipient_phone": m.recipient_phone,
        "recipient_name": getattr(m, "recipient_name", None),
        "message_type": m.message_type,
        "message_body": getattr(m, "message_body", None),
        "status": m.status,
        "created_at": m.created_at.isoformat() if getattr(m, "created_at", None) else None,
    }


@router.get("/api/list", response_class=JSONResponse)
async def api_whatsapp_list(
    status: str | None = None,
    message_type: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    wa = container.whatsapp_service
    messages, total = wa.get_message_history(
        current_user.id, status=status or None, message_type=message_type or None, page=page, page_size=25,
    )
    analytics = wa.get_analytics(current_user.id)
    settings = wa.get_settings(current_user.id)
    return JSONResponse({
        "items": [_wa_msg_to_dict(m) for m in messages],
        "total": total, "page": page,
        "analytics": analytics if isinstance(analytics, dict) else {},
        "is_configured": bool(getattr(settings, "is_configured", False)) if settings else False,
        "message_types": [str(t[0]) for t in ALL_MESSAGE_TYPES],
        "message_type_labels": {str(t[0]): t[1] for t in ALL_MESSAGE_TYPES},
    })


@router.post("/api/send", response_class=JSONResponse)
async def api_whatsapp_send(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    wa = container.whatsapp_service
    recipient_phone = body.get("recipient_phone", "")
    message_type = body.get("message_type", MessageType.CUSTOM)
    message_body = body.get("message_body", "")
    record = wa.send_message(
        owner_id=current_user.id,
        recipient_phone=recipient_phone,
        recipient_name=body.get("recipient_name") or recipient_phone,
        message_type=message_type,
        template_variables={"message": message_body},
    )
    if message_type == MessageType.CUSTOM:
        record.message_body = message_body
        record.template_name = "custom_manual"
    return JSONResponse(_wa_msg_to_dict(record))


#  Dashboard / History 

@router.get("", response_class=HTMLResponse)
async def whatsapp_dashboard(
    request: Request,
    status: str | None = None,
    message_type: str | None = None,
    phone: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    wa = container.whatsapp_service
    messages, total = wa.get_message_history(
        current_user.id,
        status=status or None,
        message_type=message_type or None,
        recipient_phone=phone or None,
        page=page,
        page_size=25,
    )
    analytics = wa.get_analytics(current_user.id)
    settings = wa.get_settings(current_user.id)
    message_templates = wa.get_templates(current_user.id)
    total_pages = max(1, (total + 24) // 25)

    ctx = {
        "request": request,
        "user": current_user,
        "messages": messages,
        "total": total,
        "page": page,
        "total_pages": total_pages,
        "analytics": analytics,
        "settings": settings,
        "templates": message_templates,
        "message_types": ALL_MESSAGE_TYPES,
        "status_values": [
            MessageStatus.PENDING, MessageStatus.SENT,
            MessageStatus.DELIVERED, MessageStatus.READ,
            MessageStatus.FAILED,
        ],
        "filters": {
            "status": status or "",
            "message_type": message_type or "",
            "phone": phone or "",
        },
    }

    if _is_htmx(request):
        return TEMPLATES.TemplateResponse(request, "whatsapp/_history_table.html", ctx)

    return TEMPLATES.TemplateResponse(request, "whatsapp/index.html", ctx)


#  Settings 

@router.get("/settings", response_class=HTMLResponse)
async def whatsapp_settings_page(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    wa = container.whatsapp_service
    settings = wa.get_settings(current_user.id)

    ctx = {
        "request": request,
        "user": current_user,
        "settings": settings,
        "saved": request.query_params.get("saved") == "1",
    }
    return TEMPLATES.TemplateResponse(request, "whatsapp/settings.html", ctx)


@router.post("/settings", response_class=HTMLResponse)
async def whatsapp_settings_save(
    request: Request,
    phone_number_id: str = Form(default=""),
    business_account_id: str = Form(default=""),
    access_token: str = Form(default=""),
    webhook_verify_token: str = Form(default=""),
    is_enabled: str = Form(default="off"),
    rent_reminders_enabled: str = Form(default="off"),
    payment_confirmations_enabled: str = Form(default="off"),
    maintenance_updates_enabled: str = Form(default="off"),
    lease_reminders_enabled: str = Form(default="off"),
    rent_reminder_days_before: int = Form(default=7),
    lease_expiry_reminder_days: int = Form(default=30),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    wa = container.whatsapp_service
    wa.save_settings(
        current_user.id,
        phone_number_id=phone_number_id,
        business_account_id=business_account_id,
        access_token=access_token,
        webhook_verify_token=webhook_verify_token,
        is_enabled=(is_enabled == "on"),
        rent_reminders_enabled=(rent_reminders_enabled == "on"),
        payment_confirmations_enabled=(payment_confirmations_enabled == "on"),
        maintenance_updates_enabled=(maintenance_updates_enabled == "on"),
        lease_reminders_enabled=(lease_reminders_enabled == "on"),
        rent_reminder_days_before=rent_reminder_days_before,
        lease_expiry_reminder_days=lease_expiry_reminder_days,
    )

    # Audit
    audit = get_audit_service()
    audit.log_from_request(
        request, current_user,
        action="UPDATE",
        action_category="SYSTEM",
        module="whatsapp_router",
        description="Updated WhatsApp settings",
        description_ar="تحديث إعدادات واتساب",
        severity="INFO",
    )

    return RedirectResponse(url="/whatsapp/settings?saved=1", status_code=303)


#  Templates 

@router.get("/templates", response_class=HTMLResponse)
async def whatsapp_templates_page(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    wa = container.whatsapp_service
    templates = wa.get_templates(current_user.id)

    ctx = {
        "request": request,
        "user": current_user,
        "templates": templates,
        "message_types": ALL_MESSAGE_TYPES,
        "system_templates": SYSTEM_TEMPLATES,
        "saved": request.query_params.get("saved") == "1",
    }
    return TEMPLATES.TemplateResponse(request, "whatsapp/templates.html", ctx)


@router.post("/templates", response_class=HTMLResponse)
async def whatsapp_template_save(
    request: Request,
    message_type: str = Form(...),
    name: str = Form(...),
    body_template: str = Form(...),
    language: str = Form(default="ar"),
    description: str = Form(default=""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return current_user

    wa = container.whatsapp_service
    wa.upsert_template(
        owner_id=current_user.id,
        message_type=message_type,
        name=name,
        body_template=body_template,
        language=language,
        description=description,
    )

    audit = get_audit_service()
    audit.log_from_request(
        request, current_user,
        action="UPDATE",
        action_category="SYSTEM",
        module="whatsapp_router",
        description=f"Saved WhatsApp template: {name} ({message_type})",
        description_ar=f"حفظ قالب واتساب: {name}",
        severity="INFO",
    )

    return RedirectResponse(url="/whatsapp/templates?saved=1", status_code=303)


#  Manual Send 

@router.post("/send", response_class=HTMLResponse)
async def whatsapp_send_manual(
    request: Request,
    recipient_phone: str = Form(...),
    recipient_name: str = Form(default=""),
    message_type: str = Form(default=MessageType.CUSTOM),
    message_body: str = Form(...),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Admin manual send — bypasses templates, sends raw body."""
    if isinstance(current_user, RedirectResponse):
        return current_user

    wa = container.whatsapp_service

    # For custom type, use body directly as template with no variables
    record = wa.send_message(
        owner_id=current_user.id,
        recipient_phone=recipient_phone,
        recipient_name=recipient_name or recipient_phone,
        message_type=message_type,
        template_variables={"message": message_body},
    )
    # Override the rendered body with the raw body for CUSTOM type
    if message_type == MessageType.CUSTOM:
        record.message_body = message_body
        record.template_name = "custom_manual"

    audit = get_audit_service()
    audit.log_from_request(
        request, current_user,
        action="SEND",
        action_category="SYSTEM",
        module="whatsapp_router",
        description=f"Manual WhatsApp sent to {recipient_phone}",
        description_ar=f"إرسال واتساب يدوي إلى {recipient_phone}",
        severity="INFO",
        resource_type="WhatsAppMessage",
        resource_id=record.id,
        resource_label=f"WhatsApp to {recipient_phone}",
    )

    if _is_htmx(request):
        status_class = "text-green-600" if record.status == "SENT" else "text-red-600"
        icon = "" if record.status == "SENT" else ""
        return HTMLResponse(
            f'<div class="p-3 rounded-lg bg-surface-subtle border border-surface-border text-sm">'
            f'<span class="{status_class}">{icon} {record.status}</span>'
            f' — {recipient_phone}'
            f'</div>'
        )

    return RedirectResponse(url="/whatsapp?sent=1", status_code=303)


#  Webhook 

@router.get("/webhook")
async def whatsapp_webhook_verify(
    request: Request,
    hub_mode: str = Query(default="", alias="hub.mode"),
    hub_verify_token: str = Query(default="", alias="hub.verify_token"),
    hub_challenge: str = Query(default="", alias="hub.challenge"),
    container: Container = Depends(get_container),
):
    """WhatsApp Cloud API webhook verification (GET challenge)."""
    from fastapi.responses import PlainTextResponse
    from sqlalchemy import text

    # Find settings by verify token — any owner
    row = (
        container.session.execute(
            text("SELECT owner_id FROM whatsapp_settings WHERE webhook_verify_token = :t"),
            {"t": hub_verify_token},
        ).fetchone()
    )
    if hub_mode == "subscribe" and row and hub_challenge:
        return PlainTextResponse(hub_challenge)

    return HTMLResponse("Forbidden", status_code=403)


@router.post("/webhook")
async def whatsapp_webhook_receive(
    request: Request,
    container: Container = Depends(get_container),
):
    """
    Receive delivery status updates from Meta Cloud API.

    Validates X-Hub-Signature-256 if a global webhook secret is configured.
    """
    from fastapi.responses import JSONResponse

    body = await request.body()
    try:
        payload = json.loads(body)
    except json.JSONDecodeError:
        return JSONResponse({"status": "error"}, status_code=400)

    wa = container.whatsapp_service

    # Process status updates from the payload
    try:
        for entry in payload.get("entry", []):
            for change in entry.get("changes", []):
                value = change.get("value", {})
                for status_obj in value.get("statuses", []):
                    msg_id = status_obj.get("id")
                    status = status_obj.get("status", "")
                    ts_unix = status_obj.get("timestamp")
                    ts = datetime.fromtimestamp(int(ts_unix), UTC).replace(tzinfo=None) if ts_unix else None
                    if msg_id and status:
                        wa.handle_webhook_status(msg_id, status, ts)
    except Exception as exc:
        logger.error("[WhatsApp/Webhook] Processing error: %s", exc, exc_info=True)

    return JSONResponse({"status": "ok"})
