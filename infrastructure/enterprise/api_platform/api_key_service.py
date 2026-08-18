"""
infrastructure/enterprise/api_platform/api_key_service.py
==========================================================
Enterprise API Platform — API key lifecycle, scopes, rate limiting, webhooks.
Additive — extends existing /api/v1/ REST endpoints without modifying them.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
from datetime import UTC, datetime, timedelta
from typing import Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

# Available API scopes
API_SCOPES = {
    "read":              "Read access to all resources",
    "write":             "Create and update resources",
    "delete":            "Delete resources",
    "properties:read":   "Read properties",
    "properties:write":  "Create/update properties",
    "tenants:read":      "Read tenants",
    "tenants:write":     "Create/update tenants",
    "contracts:read":    "Read contracts/leases",
    "contracts:write":   "Create/update contracts",
    "payments:read":     "Read payments",
    "payments:write":    "Record payments",
    "maintenance:read":  "Read maintenance requests",
    "maintenance:write": "Create/update maintenance",
    "analytics:read":    "Read analytics and reports",
    "webhooks:manage":   "Manage webhook endpoints",
    "admin":             "Full administrative access",
}


def _generate_api_key() -> tuple[str, str, str]:
    """
    Returns (full_key, prefix, key_hash, last4).
    full_key is shown ONCE at creation — never stored.
    key_hash (SHA-256) is stored for lookup.
    """
    raw = secrets.token_urlsafe(32)
    prefix = "qp_live_"
    full_key = f"{prefix}{raw}"
    key_hash = hashlib.sha256(full_key.encode()).hexdigest()
    last4 = raw[-4:]
    return full_key, prefix, key_hash, last4


class APIKeyService:
    """Manages API key creation, validation, rotation, and revocation."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Key management
    # ------------------------------------------------------------------

    def create_api_key(
        self,
        owner_user_id: int,
        key_name: str,
        scopes: list[str],
        *,
        environment: str = "live",
        rate_limit_per_minute: int = 60,
        rate_limit_per_day: int = 10_000,
        description: str = "",
        expires_in_days: Optional[int] = None,
        company_id: Optional[int] = None,
    ) -> dict:
        """
        Create a new API key.
        Returns the full key in `plaintext_key` — shown ONCE, never retrievable.
        """
        from infrastructure.database.models.enterprise_models import APIKeyORM

        # Validate scopes
        invalid = [s for s in scopes if s not in API_SCOPES]
        if invalid:
            return {"success": False, "error": f"Invalid scopes: {invalid}"}

        full_key, prefix, key_hash, last4 = _generate_api_key()
        webhook_secret = secrets.token_hex(32)

        expires_at = None
        if expires_in_days:
            expires_at = datetime.now(UTC).replace(tzinfo=None) + timedelta(days=expires_in_days)

        api_key = APIKeyORM(
            owner_user_id=owner_user_id,
            company_id=company_id,
            key_name=key_name,
            key_prefix=prefix,
            key_hash=key_hash,
            key_last4=last4,
            scopes_json=json.dumps(scopes),
            environment=environment,
            rate_limit_per_minute=rate_limit_per_minute,
            rate_limit_per_day=rate_limit_per_day,
            description=description,
            webhook_secret=webhook_secret,
            expires_at=expires_at,
        )
        self._session.add(api_key)
        self._session.flush()

        logger.info("API key created id=%s owner=%s scopes=%s", api_key.id, owner_user_id, scopes)

        return {
            "success": True,
            "id": api_key.id,
            "key_name": key_name,
            "plaintext_key": full_key,
            "key_prefix": prefix,
            "key_last4": last4,
            "scopes": scopes,
            "environment": environment,
            "webhook_secret": webhook_secret,
            "expires_at": expires_at.isoformat() if expires_at else None,
            "notice": "Store this key securely — it will not be shown again.",
        }

    def validate_api_key(self, raw_key: str) -> Optional[dict]:
        """
        Validate an API key from a request header.
        Returns key info dict or None if invalid.
        """
        from infrastructure.database.models.enterprise_models import APIKeyORM

        if not raw_key or not raw_key.startswith("qp_"):
            return None

        key_hash = hashlib.sha256(raw_key.encode()).hexdigest()
        api_key = (
            self._session.query(APIKeyORM)
            .filter_by(key_hash=key_hash, is_active=True)
            .first()
        )
        if api_key is None or not api_key.is_valid:
            return None

        # Update usage stats
        api_key.last_used_at = datetime.now(UTC).replace(tzinfo=None)
        api_key.total_requests += 1
        self._session.flush()

        return {
            "key_id": api_key.id,
            "owner_user_id": api_key.owner_user_id,
            "company_id": api_key.company_id,
            "scopes": api_key.scopes,
            "environment": api_key.environment,
            "rate_limit_per_minute": api_key.rate_limit_per_minute,
            "rate_limit_per_day": api_key.rate_limit_per_day,
        }

    def check_rate_limit(self, key_id: int, per_minute: int, per_day: int) -> dict:
        """
        Check and record a rate limit window.
        Returns {"allowed": bool, "retry_after": int|None}
        """
        from infrastructure.database.models.enterprise_models import APIRateLimitORM
        now = datetime.now(UTC).replace(tzinfo=None)
        minute_window = now.replace(second=0, microsecond=0)
        day_window = now.replace(hour=0, minute=0, second=0, microsecond=0)

        def _get_or_create_window(window_start, window_type):
            record = (
                self._session.query(APIRateLimitORM)
                .filter_by(api_key_id=key_id, window_start=window_start, window_type=window_type)
                .first()
            )
            if record is None:
                record = APIRateLimitORM(
                    api_key_id=key_id,
                    window_start=window_start,
                    window_type=window_type,
                    request_count=0,
                )
                self._session.add(record)
                self._session.flush()
            return record

        minute_rec = _get_or_create_window(minute_window, "minute")
        day_rec = _get_or_create_window(day_window, "day")

        if minute_rec.request_count >= per_minute:
            return {"allowed": False, "retry_after": 60, "reason": "per_minute_limit"}
        if day_rec.request_count >= per_day:
            retry_secs = int((day_window + timedelta(days=1) - now).total_seconds())
            return {"allowed": False, "retry_after": retry_secs, "reason": "per_day_limit"}

        minute_rec.request_count += 1
        day_rec.request_count += 1
        self._session.flush()
        return {
            "allowed": True,
            "remaining_minute": per_minute - minute_rec.request_count,
            "remaining_day": per_day - day_rec.request_count,
        }

    def revoke_api_key(self, key_id: int, owner_user_id: int, reason: str = "") -> bool:
        from infrastructure.database.models.enterprise_models import APIKeyORM
        key = (
            self._session.query(APIKeyORM)
            .filter_by(id=key_id, owner_user_id=owner_user_id)
            .first()
        )
        if key is None:
            return False
        key.is_active = False
        key.revoked_at = datetime.now(UTC).replace(tzinfo=None)
        key.revoke_reason = reason
        self._session.flush()
        logger.info("API key revoked id=%s reason=%s", key_id, reason)
        return True

    def list_api_keys(self, owner_user_id: int) -> list[dict]:
        from infrastructure.database.models.enterprise_models import APIKeyORM
        keys = (
            self._session.query(APIKeyORM)
            .filter_by(owner_user_id=owner_user_id, is_active=True)
            .order_by(APIKeyORM.created_at.desc())
            .all()
        )
        return [
            {
                "id": k.id,
                "key_name": k.key_name,
                "key_prefix": k.key_prefix,
                "key_last4": k.key_last4,
                "scopes": k.scopes,
                "environment": k.environment,
                "total_requests": k.total_requests,
                "last_used_at": k.last_used_at.isoformat() if k.last_used_at else None,
                "expires_at": k.expires_at.isoformat() if k.expires_at else None,
                "is_expired": k.is_expired,
                "created_at": k.created_at.isoformat(),
            }
            for k in keys
        ]

    def get_available_scopes(self) -> dict:
        return API_SCOPES


class WebhookService:
    """Manages webhook endpoint registration and event delivery."""

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Endpoint management
    # ------------------------------------------------------------------

    def register_webhook(
        self,
        owner_user_id: int,
        endpoint_url: str,
        events: list[str],
        *,
        description: str = "",
        timeout_seconds: int = 30,
        retry_count: int = 3,
        company_id: Optional[int] = None,
    ) -> dict:
        from infrastructure.database.models.enterprise_models import WebhookEndpointORM

        secret = secrets.token_hex(32)
        endpoint = WebhookEndpointORM(
            owner_user_id=owner_user_id,
            company_id=company_id,
            endpoint_url=endpoint_url,
            description=description,
            events_json=json.dumps(events),
            secret_key=secret,
            timeout_seconds=timeout_seconds,
            retry_count=retry_count,
        )
        self._session.add(endpoint)
        self._session.flush()

        return {
            "id": endpoint.id,
            "endpoint_url": endpoint_url,
            "events": events,
            "signing_secret": secret,
            "notice": "Store the signing_secret to verify webhook payloads.",
        }

    def list_webhooks(self, owner_user_id: int) -> list[dict]:
        from infrastructure.database.models.enterprise_models import WebhookEndpointORM
        endpoints = (
            self._session.query(WebhookEndpointORM)
            .filter_by(owner_user_id=owner_user_id, is_active=True)
            .all()
        )
        return [
            {
                "id": e.id,
                "endpoint_url": e.endpoint_url,
                "description": e.description,
                "events": e.subscribed_events,
                "total_deliveries": e.total_deliveries,
                "failed_deliveries": e.failed_deliveries,
                "last_triggered_at": e.last_triggered_at.isoformat() if e.last_triggered_at else None,
                "created_at": e.created_at.isoformat(),
            }
            for e in endpoints
        ]

    def delete_webhook(self, webhook_id: int, owner_user_id: int) -> bool:
        from infrastructure.database.models.enterprise_models import WebhookEndpointORM
        endpoint = (
            self._session.query(WebhookEndpointORM)
            .filter_by(id=webhook_id, owner_user_id=owner_user_id)
            .first()
        )
        if endpoint is None:
            return False
        endpoint.is_active = False
        self._session.flush()
        return True

    # ------------------------------------------------------------------
    # Event dispatch
    # ------------------------------------------------------------------

    def dispatch_event(
        self,
        owner_user_id: int,
        event_type: str,
        payload: dict,
        event_id: Optional[str] = None,
    ) -> list[int]:
        """
        Dispatch an event to all matching webhook endpoints.
        Returns list of delivery IDs.
        """
        from infrastructure.database.models.enterprise_models import (
            WebhookEndpointORM, WebhookDeliveryORM,
        )

        event_id = event_id or secrets.token_hex(16)
        endpoints = (
            self._session.query(WebhookEndpointORM)
            .filter_by(owner_user_id=owner_user_id, is_active=True)
            .all()
        )

        delivery_ids = []
        for endpoint in endpoints:
            if not endpoint.subscribes_to(event_type):
                continue

            delivery = WebhookDeliveryORM(
                webhook_id=endpoint.id,
                event_type=event_type,
                event_id=event_id,
                payload_json=json.dumps(payload),
                status="pending",
            )
            self._session.add(delivery)
            self._session.flush()
            delivery_ids.append(delivery.id)

            # Attempt delivery synchronously (best-effort)
            self._attempt_delivery(delivery, endpoint)

        return delivery_ids

    def _attempt_delivery(self, delivery, endpoint) -> None:
        """HTTP POST the payload to the webhook endpoint."""
        try:
            import httpx
        except ImportError:
            logger.warning("httpx not available for webhook delivery")
            delivery.status = "failed"
            delivery.error_message = "httpx not installed"
            return

        now = datetime.now(UTC).replace(tzinfo=None)
        delivery.attempt_count += 1
        delivery.last_attempt_at = now

        # Sign the payload
        sig = self._sign_payload(endpoint.secret_key, delivery.payload_json)
        headers = {
            "Content-Type": "application/json",
            "X-QatariProp-Event": delivery.event_type,
            "X-QatariProp-Signature": sig,
            "X-QatariProp-Event-ID": delivery.event_id,
            "X-QatariProp-Timestamp": str(int(time.time())),
        }

        start_ms = int(time.time() * 1000)
        try:
            with httpx.Client(timeout=endpoint.timeout_seconds) as client:
                resp = client.post(
                    endpoint.endpoint_url,
                    content=delivery.payload_json,
                    headers=headers,
                )
            delivery.response_status_code = resp.status_code
            delivery.response_body = resp.text[:2000]
            delivery.duration_ms = int(time.time() * 1000) - start_ms

            if 200 <= resp.status_code < 300:
                delivery.status = "delivered"
                delivery.delivered_at = datetime.now(UTC).replace(tzinfo=None)
                endpoint.total_deliveries += 1
            else:
                delivery.status = "failed"
                delivery.error_message = f"HTTP {resp.status_code}"
                endpoint.failed_deliveries += 1

        except Exception as exc:
            delivery.status = "failed"
            delivery.error_message = str(exc)[:500]
            delivery.duration_ms = int(time.time() * 1000) - start_ms
            endpoint.failed_deliveries += 1
            logger.warning("Webhook delivery failed endpoint=%s: %s", endpoint.id, exc)

        endpoint.last_triggered_at = datetime.now(UTC).replace(tzinfo=None)
        self._session.flush()

    def _sign_payload(self, secret: str, payload: str) -> str:
        return hmac.new(
            secret.encode("utf-8"),
            payload.encode("utf-8"),
            hashlib.sha256,
        ).hexdigest()

    def get_delivery_history(
        self, webhook_id: int, owner_user_id: int, limit: int = 50
    ) -> list[dict]:
        from infrastructure.database.models.enterprise_models import (
            WebhookEndpointORM, WebhookDeliveryORM,
        )
        # Verify ownership
        endpoint = (
            self._session.query(WebhookEndpointORM)
            .filter_by(id=webhook_id, owner_user_id=owner_user_id)
            .first()
        )
        if endpoint is None:
            return []

        deliveries = (
            self._session.query(WebhookDeliveryORM)
            .filter_by(webhook_id=webhook_id)
            .order_by(WebhookDeliveryORM.created_at.desc())
            .limit(limit)
            .all()
        )
        return [
            {
                "id": d.id,
                "event_type": d.event_type,
                "event_id": d.event_id,
                "status": d.status,
                "attempt_count": d.attempt_count,
                "response_status_code": d.response_status_code,
                "duration_ms": d.duration_ms,
                "error_message": d.error_message,
                "created_at": d.created_at.isoformat(),
                "delivered_at": d.delivered_at.isoformat() if d.delivered_at else None,
            }
            for d in deliveries
        ]
