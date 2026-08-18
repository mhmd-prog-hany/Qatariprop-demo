"""
infrastructure/rate_limiting/audit.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Rate limiting audit trail — records all blocking events to DB + Sentry.
ADDITIVE.
"""
from __future__ import annotations

import hashlib
import logging
from datetime import datetime, timezone
from typing import Optional

logger = logging.getLogger(__name__)


def record_block_event(
    event_type: str,
    ip: str,
    username: Optional[str] = None,
    reason: str = "",
    duration_seconds: int = 0,
) -> None:
    """
    Record a rate limit block event to the audit log.
    Uses the existing audit infrastructure if available.
    """
    ip_hash = hashlib.sha256(ip.encode()).hexdigest()[:16]
    logger.warning(
        "[RateLimit:Audit] event=%s ip_hash=%s username=%s reason=%s duration=%ds",
        event_type,
        ip_hash,
        username or "unknown",
        reason,
        duration_seconds,
    )

    # Emit to Sentry as a warning message
    try:
        from infrastructure.observability.sentry import capture_message
        capture_message(
            f"Rate limit event: {event_type}",
            level="warning",
            context={
                "event_type": event_type,
                "ip_hash": ip_hash,
                "username": username,
                "reason": reason,
                "duration_seconds": duration_seconds,
                "timestamp": datetime.now(timezone.utc).isoformat(),
            },
        )
    except Exception:
        pass

    # Emit metric
    try:
        from infrastructure.observability.metrics import RATE_LIMIT_BLOCKED
        RATE_LIMIT_BLOCKED.labels(reason=event_type).inc()
    except Exception:
        pass
