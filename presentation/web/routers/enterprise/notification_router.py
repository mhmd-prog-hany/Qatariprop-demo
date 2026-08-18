"""
presentation/web/routers/enterprise/notification_router.py
===========================================================
Unified Notification Center REST API.
"""
from __future__ import annotations
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel
from infrastructure.container import Container
from infrastructure.enterprise.notification_center.notification_service import NotificationService
from presentation.web.deps import get_container, get_current_user, require_authenticated_user

router = APIRouter(prefix="/enterprise/notifications", tags=["Enterprise: Notifications"])


class SendNotificationRequest(BaseModel):
    notification_type: str
    title: str
    body: str
    channel: str = "in_app"
    recipient_user_id: Optional[int] = None
    recipient_email: str = ""
    title_ar: str = ""
    body_ar: str = ""
    action_url: str = ""
    icon: str = "bell"
    priority: str = "normal"
    entity_type: str = ""
    entity_id: Optional[int] = None


class BroadcastRequest(BaseModel):
    title: str
    body: str
    title_ar: str = ""
    body_ar: str = ""
    channels: list[str] = ["in_app"]
    recipient_user_ids: list[int]


class PreferenceUpdateRequest(BaseModel):
    notification_type: str
    channels: dict
    frequency: str = "immediate"


@router.get("/inbox")
async def get_inbox(
    unread_only: bool = Query(False),
    limit: int = Query(50, le=100),
    offset: int = Query(0, ge=0),
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = NotificationService(container.session)
    return svc.get_inbox(current_user.id, unread_only=unread_only, limit=limit, offset=offset)


@router.post("/inbox/{message_id}/read")
async def mark_message_read(
    message_id: int,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = NotificationService(container.session)
    if not svc.mark_read(current_user.id, message_id):
        raise HTTPException(status_code=404, detail="Message not found.")
    return {"success": True}


@router.post("/inbox/read-all")
async def mark_all_read(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = NotificationService(container.session)
    count = svc.mark_all_read(current_user.id)
    return {"success": True, "marked_read": count}


@router.post("/send", status_code=201)
async def send_notification(
    req: SendNotificationRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = NotificationService(container.session)
    nid = svc.send(
        owner_user_id=current_user.id,
        **req.model_dump(),
    )
    return {"id": nid}


@router.post("/broadcast", status_code=201)
async def broadcast_notification(
    req: BroadcastRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = NotificationService(container.session)
    result = svc.broadcast(
        owner_user_id=current_user.id,
        title=req.title,
        body=req.body,
        title_ar=req.title_ar,
        body_ar=req.body_ar,
        channels=req.channels,
        target_user_ids=req.recipient_user_ids,
    )
    return result


@router.get("/preferences")
async def get_preferences(
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = NotificationService(container.session)
    return svc.get_preferences(current_user.id)


@router.put("/preferences")
async def update_preference(
    req: PreferenceUpdateRequest,
    current_user=Depends(require_authenticated_user),
    container: Container = Depends(get_container),
):
    svc = NotificationService(container.session)
    svc.update_preference(
        current_user.id,
        req.notification_type,
        req.channels,
        frequency=req.frequency,
    )
    return {"success": True}


#  WebSocket + SSE real-time endpoints 

import asyncio
import json as _json
from fastapi.responses import StreamingResponse
from infrastructure.notifications.ws_manager import ws_manager


@router.websocket("/ws")
async def notifications_ws(websocket: WebSocket):
    """
    ws://host/enterprise/notifications/ws?token=<session_username>
    Client sends: {"type": "ping"}
    Server sends: notification JSON payloads in real-time.
    Auth: read username from WS session cookie (Starlette SessionMiddleware
    injects .session onto the websocket scope).
    """
    session = websocket.scope.get("session", {})
    username = session.get("username")
    if not username:
        await websocket.close(code=4001)
        return

    # Resolve user_id from username (use a short-lived DB session)
    from infrastructure.database.base import SessionFactory
    from infrastructure.database.models.user import UserORM
    with SessionFactory() as db:
        user = db.query(UserORM).filter_by(username=username).first()
    if not user:
        await websocket.close(code=4003)
        return

    user_id = user.id
    await ws_manager.connect(user_id, websocket)
    try:
        while True:
            data = await websocket.receive_text()
            msg = _json.loads(data)
            if msg.get("type") == "ping":
                await websocket.send_text(_json.dumps({"type": "pong"}))
    except WebSocketDisconnect:
        pass
    finally:
        await ws_manager.disconnect(user_id, websocket)


@router.get("/sse")
async def notifications_sse(request: Request):
    """
    GET /enterprise/notifications/sse  — Server-Sent Events fallback.
    """
    username = request.session.get("username")
    if not username:
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "unauthenticated"}, status_code=401)

    from infrastructure.database.base import SessionFactory
    from infrastructure.database.models.user import UserORM
    with SessionFactory() as db:
        user = db.query(UserORM).filter_by(username=username).first()
    if not user:
        from fastapi.responses import JSONResponse
        return JSONResponse({"error": "user not found"}, status_code=404)

    user_id = user.id

    async def event_stream():
        q = await ws_manager.sse_subscribe(user_id)
        try:
            yield "retry: 3000\n\n"
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await asyncio.wait_for(q.get(), timeout=25)
                    yield f"data: {payload}\n\n"
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            await ws_manager.sse_unsubscribe(user_id, q)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
