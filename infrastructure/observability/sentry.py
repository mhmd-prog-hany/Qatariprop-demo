"""
infrastructure/observability/sentry.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Sentry integration for QatariProp — Phase 4.
ADDITIVE — does NOT modify any existing code.

Captures:
  - Backend exceptions with full context
  - Scheduled job failures
  - Queue processing failures
  - Integration failures (payment gateways, WhatsApp)
  - User + Tenant context on every event
  - Release tracking with version tags
  - Performance monitoring (transactions)
"""
from __future__ import annotations

import logging
import os
from typing import Optional

logger = logging.getLogger(__name__)

#  Sentry import (graceful degradation) 

try:
    import sentry_sdk
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration
    from sentry_sdk.integrations.redis import RedisIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration
    _SENTRY_AVAILABLE = True
except ImportError:
    _SENTRY_AVAILABLE = False
    logger.warning("[Observability] sentry-sdk not installed — Sentry disabled")


def init_sentry() -> bool:
    """
    Initialise Sentry SDK using SENTRY_DSN from environment.
    Safe to call multiple times (idempotent).
    Returns True if Sentry is active.
    """
    if not _SENTRY_AVAILABLE:
        return False

    dsn = os.getenv("SENTRY_DSN", "")
    if not dsn:
        logger.info("[Observability] SENTRY_DSN not set — Sentry disabled")
        return False

    try:
        from infrastructure.config.settings import get_settings
        settings = get_settings()

        sentry_sdk.init(
            dsn=dsn,
            environment=settings.APP_ENV,
            release=f"qatariprop@{settings.APP_VERSION}",

            # Integrations
            integrations=[
                FastApiIntegration(transaction_style="url"),
                SqlalchemyIntegration(),
                RedisIntegration(),
                LoggingIntegration(
                    level=logging.WARNING,      # capture WARNING and above as breadcrumbs
                    event_level=logging.ERROR,  # send ERROR and above as events
                ),
            ],

            # Performance — capture 10% of transactions in production
            traces_sample_rate=float(os.getenv("SENTRY_TRACES_SAMPLE_RATE", "0.1")),

            # Profile 10% of sampled transactions
            profiles_sample_rate=float(os.getenv("SENTRY_PROFILES_SAMPLE_RATE", "0.1")),

            # Don't send PII by default
            send_default_pii=False,

            # Attach request data
            request_bodies="small",

            # Ignore common non-actionable errors
            ignore_errors=[
                KeyboardInterrupt,
            ],

            # Before-send hook to enrich events
            before_send=_before_send,
        )

        logger.info(
            "[Observability] Sentry initialised: env=%s release=qatariprop@%s",
            settings.APP_ENV, settings.APP_VERSION,
        )
        return True

    except Exception as exc:
        logger.error("[Observability] Sentry init failed: %s", exc)
        return False


def _before_send(event: dict, hint: dict) -> Optional[dict]:
    """
    Enrich every Sentry event before dispatch.
    Strips sensitive fields (passwords, tokens) from request data.
    """
    # Strip sensitive fields from request body
    if "request" in event:
        data = event["request"].get("data", {})
        if isinstance(data, dict):
            for field in ("password", "token", "secret", "api_key", "credit_card"):
                if field in data:
                    data[field] = "[REDACTED]"

    return event


#  Context setters 

def set_user_context(user_id: int, username: str, role: str) -> None:
    """Set Sentry user context for the current request."""
    if not _SENTRY_AVAILABLE:
        return
    sentry_sdk.set_user({"id": str(user_id), "username": username, "role": role})


def set_tenant_context(owner_id: int, company_name: Optional[str] = None) -> None:
    """Set Sentry tenant context as tags."""
    if not _SENTRY_AVAILABLE:
        return
    sentry_sdk.set_tag("tenant.owner_id", str(owner_id))
    if company_name:
        sentry_sdk.set_tag("tenant.company_name", company_name)


def clear_context() -> None:
    """Clear Sentry scope (call at end of request)."""
    if not _SENTRY_AVAILABLE:
        return
    sentry_sdk.set_user(None)


#  Manual capture helpers 

def capture_exception(exc: Exception, context: Optional[dict] = None) -> Optional[str]:
    """Capture an exception manually with optional extra context."""
    if not _SENTRY_AVAILABLE:
        return None
    with sentry_sdk.push_scope() as scope:
        if context:
            for key, value in context.items():
                scope.set_extra(key, value)
        return sentry_sdk.capture_exception(exc)


def capture_message(message: str, level: str = "info", context: Optional[dict] = None) -> Optional[str]:
    """Capture a manual message/event."""
    if not _SENTRY_AVAILABLE:
        return None
    with sentry_sdk.push_scope() as scope:
        if context:
            for key, value in context.items():
                scope.set_extra(key, value)
        return sentry_sdk.capture_message(message, level=level)


def capture_job_failure(job_name: str, exc: Exception, context: Optional[dict] = None) -> Optional[str]:
    """Capture a background job failure with job-specific context."""
    if not _SENTRY_AVAILABLE:
        return None
    ctx = {"job_name": job_name, **(context or {})}
    with sentry_sdk.push_scope() as scope:
        scope.set_tag("job.name", job_name)
        scope.set_tag("event.type", "background_job_failure")
        for key, value in ctx.items():
            scope.set_extra(key, value)
        return sentry_sdk.capture_exception(exc)


#  Transaction / performance monitoring 

def start_transaction(name: str, op: str = "task"):
    """Start a Sentry performance transaction (context manager)."""
    if not _SENTRY_AVAILABLE:
        return _NoopTransaction()
    return sentry_sdk.start_transaction(name=name, op=op)


class _NoopTransaction:
    def __enter__(self): return self
    def __exit__(self, *_): pass
    def set_status(self, *_): pass
    def set_tag(self, *_): pass
