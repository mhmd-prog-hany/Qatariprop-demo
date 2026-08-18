"""
presentation/web/routers/api_v1/push_tokens_api.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
REST endpoints for mobile push token registration.
Mobile app POSTs its Expo push token here after login;
the backend stores it and uses it when sending push notifications.
"""
from __future__ import annotations

from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.orm import Session

from infrastructure.database.base import Base, SessionFactory
from infrastructure.security.jwt_auth import get_current_mobile_user

router = APIRouter(prefix="/api/v1/push-tokens", tags=[" Push Tokens"])


#  ORM model (added inline; no migration needed — CREATE TABLE IF NOT EXISTS) 

class PushTokenORM(Base):
    __tablename__ = "push_tokens"
    __table_args__ = {"extend_existing": True}

    id         = Column(Integer, primary_key=True)
    user_id    = Column(Integer, nullable=False, index=True)
    token      = Column(Text, nullable=False, unique=True)
    platform   = Column(String(16), nullable=False, default="unknown")
    device_name = Column(String(128), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None))
    updated_at = Column(DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None),
                        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None))

    def __repr__(self):
        return f"<PushToken user={self.user_id} platform={self.platform}>"


def _ensure_table():
    """Create push_tokens table if it doesn't exist yet (no migration needed)."""
    from infrastructure.database.base import engine
    PushTokenORM.__table__.create(engine, checkfirst=True)


_ensure_table()


#  Schemas 

class RegisterTokenRequest(BaseModel):
    token: str
    platform: str = "unknown"
    device_name: str = ""


#  Routes 

@router.post("", status_code=201)
async def register_push_token(
    req: RegisterTokenRequest,
    current_user=Depends(get_current_mobile_user),
):
    with SessionFactory() as db:
        existing = db.query(PushTokenORM).filter_by(token=req.token).first()
        if existing:
            # Update owner if token was re-issued to a different user
            existing.user_id    = current_user.id
            existing.platform   = req.platform
            existing.device_name = req.device_name
            existing.updated_at = datetime.now(UTC).replace(tzinfo=None)
        else:
            db.add(PushTokenORM(
                user_id     = current_user.id,
                token       = req.token,
                platform    = req.platform,
                device_name = req.device_name,
            ))
        db.commit()
    return {"status": "registered"}


@router.delete("")
async def unregister_push_token(
    req: RegisterTokenRequest,
    current_user=Depends(get_current_mobile_user),
):
    with SessionFactory() as db:
        db.query(PushTokenORM).filter_by(
            token=req.token, user_id=current_user.id
        ).delete()
        db.commit()
    return {"status": "unregistered"}


#  Helper used by NotificationService to send Expo push messages 

def get_push_tokens_for_user(user_id: int) -> list[str]:
    """Return all active Expo push tokens for a user."""
    with SessionFactory() as db:
        rows = db.query(PushTokenORM.token).filter_by(user_id=user_id).all()
    return [r[0] for r in rows]


async def send_expo_push(tokens: list[str], title: str, body: str, data: dict | None = None):
    """
    Fire-and-forget Expo Push API call.
    Uses httpx (already in requirements for async HTTP).
    """
    if not tokens:
        return
    import httpx
    import logging
    logger = logging.getLogger(__name__)
    messages = [
        {
            "to": token,
            "title": title,
            "body": body,
            "data": data or {},
            "sound": "default",
            "channelId": "default",
        }
        for token in tokens
        if token.startswith("ExponentPushToken[") or token.startswith("ExpoPushToken[")
    ]
    if not messages:
        return
    try:
        async with httpx.AsyncClient(timeout=10) as client:
            resp = await client.post(
                "https://exp.host/--/api/v2/push/send",
                json=messages,
                headers={"Accept": "application/json", "Content-Type": "application/json"},
            )
            resp.raise_for_status()
            logger.debug("[ExpoPush] sent %d messages: %s", len(messages), resp.json())
    except Exception as exc:
        logger.warning("[ExpoPush] delivery failed: %s", exc)
