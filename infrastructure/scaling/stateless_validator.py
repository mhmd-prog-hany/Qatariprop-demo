"""
infrastructure/scaling/stateless_validator.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 7 — Stateless Runtime Validation for QatariProp.
ADDITIVE — does not modify any existing code.
"""
from __future__ import annotations

import logging
import os
import socket
import time
import uuid
from dataclasses import dataclass, field
from typing import Optional

logger = logging.getLogger(__name__)

_INSTANCE_ID: str = os.environ.get(
    "INSTANCE_ID",
    f"{socket.gethostname()}-{os.getpid()}-{uuid.uuid4().hex[:8]}"
)


def get_instance_id() -> str:
    return _INSTANCE_ID


@dataclass
class StatelessValidationResult:
    instance_id: str
    hostname: str
    pid: int
    redis_connected: bool
    redis_latency_ms: Optional[float]
    session_backend: str
    local_state_risk: str
    local_state_warnings: list = field(default_factory=list)
    scaling_ready: bool = False
    timestamp: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {
            "instance_id": self.instance_id,
            "hostname": self.hostname,
            "pid": self.pid,
            "redis_connected": self.redis_connected,
            "redis_latency_ms": self.redis_latency_ms,
            "session_backend": self.session_backend,
            "local_state_risk": self.local_state_risk,
            "local_state_warnings": self.local_state_warnings,
            "scaling_ready": self.scaling_ready,
            "timestamp": self.timestamp,
        }


def validate_stateless_runtime() -> StatelessValidationResult:
    from infrastructure.config.settings import get_settings
    settings = get_settings()
    warnings: list[str] = []

    redis_connected = False
    redis_latency_ms = None
    try:
        from infrastructure.cache.redis_cluster import redis_health_check
        health = redis_health_check()
        redis_connected = health["status"] in ("healthy", "degraded")
        redis_latency_ms = health.get("latency_ms")
        if health["status"] == "degraded":
            warnings.append(f"Redis degraded: {health.get('error')}")
    except Exception as exc:
        warnings.append(f"Redis check failed: {exc}")

    session_file = getattr(settings, "SESSION_FILE", ".qatariprop_session")
    if os.path.exists(session_file):
        warnings.append(f"Local session file '{session_file}' exists (CLI-only, not web)")
        session_backend = "file"
    elif redis_connected:
        session_backend = "redis"
    else:
        session_backend = "memory"
        warnings.append("No distributed session backend — sessions are node-local")

    if not redis_connected:
        local_state_risk = "high"
        warnings.append("Redis unreachable — rate limiting and caching unavailable")
    elif session_backend == "file":
        local_state_risk = "low"
    else:
        local_state_risk = "none"

    scaling_ready = redis_connected and local_state_risk in ("none", "low")

    result = StatelessValidationResult(
        instance_id=get_instance_id(),
        hostname=socket.gethostname(),
        pid=os.getpid(),
        redis_connected=redis_connected,
        redis_latency_ms=redis_latency_ms,
        session_backend=session_backend,
        local_state_risk=local_state_risk,
        local_state_warnings=warnings,
        scaling_ready=scaling_ready,
    )

    if warnings:
        logger.warning("[Phase7] Warnings: %s", warnings)
    else:
        logger.info("[Phase7] Stateless validation passed — instance=%s", _INSTANCE_ID)
    return result


def validate_tenant_isolation(owner_id: int, probe_value: str = "isolation_probe") -> dict:
    from infrastructure.cache.redis_cluster import (
        tenant_cache_set, tenant_cache_get, tenant_cache_delete
    )
    result = {"owner_id_tested": owner_id, "isolation_verified": False, "error": None}
    try:
        key_suffix = f"isolation_test_{uuid.uuid4().hex[:8]}"
        other_owner_id = owner_id + 99999
        tenant_cache_set(owner_id, key_suffix, probe_value, ttl=10)
        read_back = tenant_cache_get(owner_id, key_suffix)
        assert read_back == probe_value, f"Read-back mismatch: {read_back!r}"
        cross_read = tenant_cache_get(other_owner_id, key_suffix)
        assert cross_read is None, f"Cross-tenant leak: {cross_read!r}"
        tenant_cache_delete(owner_id, key_suffix)
        result["isolation_verified"] = True
    except AssertionError as exc:
        result["error"] = str(exc)
        logger.error("[Phase7] Tenant isolation VIOLATION: %s", exc)
    except Exception as exc:
        result["error"] = str(exc)
    return result
