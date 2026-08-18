"""
presentation/web/routers/smart_property/router.py
==================================================
Smart Property & IoT Platform — Web Router
"""
from __future__ import annotations
from pathlib import Path
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from infrastructure.container import Container
from infrastructure.smart_property.smart_property_service import DEVICE_TYPE_REGISTRY
from presentation.web.deps import get_container, get_current_user

TEMPLATES = Jinja2Templates(directory=str(Path(__file__).parent.parent.parent / "templates"))
router = APIRouter(prefix="/smart-property", tags=["Smart Property"])


def _device_to_dict(d) -> dict:
    return {
        "id": d.id,
        "device_name": d.device_name,
        "device_type": d.device_type,
        "device_type_label": DEVICE_TYPE_REGISTRY.get(d.device_type, {}).get("label_ar", d.device_type),
        "status": getattr(d, "status", None),
        "property_id": getattr(d, "property_id", None),
        "battery_level": getattr(d, "battery_level", None),
        "signal_strength": getattr(d, "signal_strength", None),
        "health_score": getattr(d, "health_score", None),
        "last_heartbeat_at": d.last_heartbeat_at.isoformat() if getattr(d, "last_heartbeat_at", None) else None,
        "installation_location": getattr(d, "installation_location", None),
    }


@router.get("/api/dashboard", response_class=JSONResponse)
async def api_smart_dashboard(
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    svc = container.smart_property_service
    health = svc.get_fleet_health(current_user.id)
    devices, total = svc.list_devices(current_user.id, page_size=50)
    alerts, alert_total = svc.get_alerts(current_user.id, resolved=False)
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    return JSONResponse({
        "health": health if isinstance(health, dict) else {},
        "devices": [_device_to_dict(d) for d in devices],
        "total": total,
        "alerts": [
            {"id": a.id, "title": getattr(a, "title", None) or getattr(a, "alert_type", ""), "severity": getattr(a, "severity", None)}
            for a in alerts
        ],
        "alert_total": alert_total,
        "device_types": {k: v.get("label_ar", k) for k, v in DEVICE_TYPE_REGISTRY.items()},
        "properties": [{"id": p.id, "name": p.name} for p in props],
    })


@router.post("/api/devices/new", response_class=JSONResponse)
async def api_add_device(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    kwargs: dict = dict(
        device_name=body.get("device_name", ""), device_type=body.get("device_type", "smart_lock"),
        manufacturer=body.get("manufacturer") or None, model=body.get("model") or None,
        installation_location=body.get("installation_location", ""),
    )
    if body.get("property_id"):
        kwargs["property_id"] = int(body["property_id"])
    d = container.smart_property_service.add_device(current_user.id, **kwargs)
    return JSONResponse(_device_to_dict(d))


@router.get("", response_class=HTMLResponse)
async def smart_dashboard(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    svc = container.smart_property_service
    health = svc.get_fleet_health(current_user.id)
    devices, _ = svc.list_devices(current_user.id, page_size=10)
    alerts, alert_total = svc.get_alerts(current_user.id, resolved=False)
    recent_events = svc.get_access_events(current_user.id, limit=10)
    return TEMPLATES.TemplateResponse(request, "smart_property/dashboard.html", {
        "user": current_user,
        "health": health,
        "devices": devices,
        "alerts": alerts,
        "alert_total": alert_total,
        "recent_events": recent_events,
        "device_types": DEVICE_TYPE_REGISTRY,
    })


@router.get("/devices", response_class=HTMLResponse)
async def devices_list(
    request: Request,
    device_type: str | None = None,
    status: str | None = None,
    page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    svc = container.smart_property_service
    items, total = svc.list_devices(
        current_user.id, device_type=device_type, status=status, page=page
    )
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "smart_property/devices.html", {
        "user": current_user,
        "devices": items, "total": total,
        "page": page, "total_pages": total_pages,
        "device_types": DEVICE_TYPE_REGISTRY,
        "type_filter": device_type, "status_filter": status,
        "properties": props,
    })


@router.post("/devices/new", response_class=HTMLResponse)
async def add_device(
    request: Request,
    device_name: str = Form(...),
    device_type: str = Form("smart_lock"),
    property_id: int = Form(0),
    manufacturer: str = Form(""),
    model: str = Form(""),
    installation_location: str = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    kwargs: dict = dict(
        device_name=device_name, device_type=device_type,
        manufacturer=manufacturer or None, model=model or None,
        installation_location=installation_location,
    )
    if property_id:
        kwargs["property_id"] = property_id
    container.smart_property_service.add_device(current_user.id, **kwargs)
    return RedirectResponse("/smart-property/devices", status_code=303)


@router.get("/devices/{device_id}", response_class=HTMLResponse)
async def device_detail(
    request: Request, device_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    svc = container.smart_property_service
    device = svc.get_device(current_user.id, device_id)
    if not device:
        return RedirectResponse("/smart-property/devices", status_code=303)
    rules, _ = svc.list_access_rules(current_user.id, device_id=device_id)
    events = svc.get_access_events(current_user.id, device_id=device_id, limit=20)
    iot_events = svc.get_iot_events(current_user.id, device_id=device_id, limit=20)
    type_info = DEVICE_TYPE_REGISTRY.get(device.device_type, {})
    return TEMPLATES.TemplateResponse(request, "smart_property/device_detail.html", {
        "user": current_user,
        "device": device, "rules": rules,
        "events": events, "iot_events": iot_events,
        "type_info": type_info,
    })


@router.post("/devices/{device_id}/remote-unlock", response_class=JSONResponse)
async def remote_unlock(
    device_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    container.smart_property_service.remote_unlock(
        current_user.id, device_id, actor_name=current_user.full_name or current_user.username
    )
    return JSONResponse({"success": True, "message": "تم فتح القفل عن بُعد"})


@router.post("/devices/{device_id}/heartbeat", response_class=JSONResponse)
async def device_heartbeat(
    device_id: int,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """IoT device heartbeat endpoint."""
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    container.smart_property_service.update_heartbeat(
        current_user.id, device_id,
        health_score=body.get("health_score", 100),
        battery=body.get("battery"),
        signal=body.get("signal"),
    )
    return JSONResponse({"success": True})


#  Access Rules 

@router.get("/access-rules", response_class=HTMLResponse)
async def access_rules(
    request: Request, page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    svc = container.smart_property_service
    items, total = svc.list_access_rules(current_user.id, page=page)
    devices, _ = svc.list_devices(current_user.id, device_type="smart_lock")
    props, _ = container.property_service.list_properties(current_user, page=1, page_size=200)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "smart_property/access_rules.html", {
        "user": current_user,
        "rules": items, "total": total, "page": page, "total_pages": total_pages,
        "devices": devices, "properties": props,
    })


@router.post("/access-rules/new", response_class=HTMLResponse)
async def create_access_rule(
    request: Request,
    rule_name: str = Form(...),
    device_id: int = Form(0),
    subject_type: str = Form("tenant"),
    subject_name: str = Form(""),
    access_type: str = Form("scheduled"),
    valid_from: str = Form(""),
    valid_until: str = Form(""),
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    from datetime import datetime
    kwargs: dict = dict(
        rule_name=rule_name, subject_type=subject_type,
        subject_name=subject_name or None, access_type=access_type,
        created_by_id=current_user.id,
    )
    if device_id:
        kwargs["device_id"] = device_id
    if valid_from:
        try:
            kwargs["valid_from"] = datetime.strptime(valid_from, "%Y-%m-%dT%H:%M")
        except Exception:
            pass
    if valid_until:
        try:
            kwargs["valid_until"] = datetime.strptime(valid_until, "%Y-%m-%dT%H:%M")
        except Exception:
            pass
    container.smart_property_service.create_access_rule(current_user.id, **kwargs)
    return RedirectResponse("/smart-property/access-rules", status_code=303)


@router.post("/access-rules/{rule_id}/toggle", response_class=JSONResponse)
async def toggle_rule(
    rule_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    rule = container.smart_property_service.toggle_access_rule(current_user.id, rule_id)
    return JSONResponse({"success": bool(rule), "is_active": rule.is_active if rule else False})


#  Alerts 

@router.get("/alerts", response_class=HTMLResponse)
async def alerts_page(
    request: Request, page: int = 1,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse): return current_user
    svc = container.smart_property_service
    items, total = svc.get_alerts(current_user.id, resolved=False, page=page)
    total_pages = max(1, (total + 19) // 20)
    return TEMPLATES.TemplateResponse(request, "smart_property/alerts.html", {
        "user": current_user, "alerts": items, "total": total,
        "page": page, "total_pages": total_pages,
    })


@router.post("/alerts/{alert_id}/acknowledge", response_class=JSONResponse)
async def ack_alert(
    alert_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    ok = container.smart_property_service.acknowledge_alert(current_user.id, alert_id, current_user.id)
    return JSONResponse({"success": ok})


@router.post("/alerts/{alert_id}/resolve", response_class=JSONResponse)
async def resolve_alert(
    alert_id: int,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    ok = container.smart_property_service.resolve_alert(current_user.id, alert_id)
    return JSONResponse({"success": ok})


#  IoT Event Ingestion (webhook) 

@router.post("/iot/ingest", response_class=JSONResponse)
async def ingest_iot_event(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """IoT event ingestion webhook — receives events from devices."""
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    event = container.smart_property_service.ingest_iot_event(
        owner_id=current_user.id,
        device_id=body.get("device_id"),
        property_id=body.get("property_id"),
        event_category=body.get("event_category", "access"),
        event_type=body.get("event_type", "unknown"),
        severity=body.get("severity", "info"),
        payload=body.get("payload", {}),
    )
    return JSONResponse({"success": True, "event_id": event.id})


#  Vendor Integration Hub 

@router.get("/vendors", response_class=HTMLResponse)
async def vendor_hub(
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Smart Lock Vendor Integration Hub."""
    if isinstance(current_user, RedirectResponse): return current_user
    return TEMPLATES.TemplateResponse(request, "smart_property/vendors.html", {
        "user": current_user,
    })


@router.post("/vendors/{vendor_id}/connect", response_class=JSONResponse)
async def connect_vendor(
    vendor_id: str,
    request: Request,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Connect a smart lock vendor via API credentials."""
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    body = await request.json()
    # Store connection config persistently (vendor_integrations table)
    container.smart_property_service.connect_vendor(
        owner_id=current_user.id,
        vendor_id=vendor_id,
        credentials=body,
    )
    return JSONResponse({
        "success": True,
        "vendor_id": vendor_id,
        "message": f"Vendor {vendor_id} connected successfully",
    })


@router.delete("/vendors/{vendor_id}/disconnect", response_class=JSONResponse)
async def disconnect_vendor(
    vendor_id: str,
    container: Container = Depends(get_container),
    current_user=Depends(get_current_user),
):
    """Disconnect a smart lock vendor."""
    if isinstance(current_user, RedirectResponse):
        return JSONResponse({"error": "unauthorized"}, status_code=401)
    container.smart_property_service.disconnect_vendor(
        owner_id=current_user.id,
        vendor_id=vendor_id,
    )
    return JSONResponse({"success": True, "vendor_id": vendor_id})
