"""
infrastructure/audit/hooks.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Non-invasive audit integration helpers.

Provides:
  AuditableMixin  — add to any service class to get audit_log() helper
  audit_action    — decorator for service methods
  build_snapshot  — serialise a domain entity to a safe dict snapshot

These helpers let existing services adopt audit logging with MINIMAL
code changes — they are designed for SAFE EVOLUTION, not refactoring.

أدوات التكامل مع سجل التدقيق — مُدمجة بأمان مع الخدمات القائمة
"""
from __future__ import annotations

import functools
import logging
from typing import Any, Callable, TypeVar

from infrastructure.audit import AuditEntry, AuditService, get_audit_service

logger = logging.getLogger(__name__)

_SENSITIVE = frozenset({
    "password", "password_hash", "hashed_password",
    "token", "access_token", "refresh_token",
    "secret", "private_key", "api_key", "national_id",
})

F = TypeVar("F", bound=Callable[..., Any])


# 
# Snapshot builder
# 

def build_snapshot(entity: Any, *, exclude: set[str] | None = None) -> dict:
    """
    Safely convert a domain entity / ORM object to an audit snapshot dict.

    - Strips sensitive fields automatically
    - Converts Decimal, date, datetime, Enum to serialisable types
    - Handles dataclasses, __dict__, and SQLAlchemy ORM objects
    """

    exclude = (exclude or set()) | _SENSITIVE
    data: dict = {}

    # Try ORM inspection first (SQLAlchemy mapped objects)
    try:
        from sqlalchemy import inspect as sa_inspect
        state = sa_inspect(entity)
        for col in state.mapper.column_attrs:
            k = col.key
            if k.lower() in exclude:
                data[k] = "***REDACTED***"
                continue
            v = getattr(entity, k, None)
            data[k] = _serialise(v)
        return data
    except Exception:
        pass

    # Dataclass / __dict__ fallback
    raw = {}
    if hasattr(entity, "__dict__"):
        raw = {k: v for k, v in entity.__dict__.items() if not k.startswith("_")}
    elif hasattr(entity, "__dataclass_fields__"):
        raw = {k: getattr(entity, k) for k in entity.__dataclass_fields__}

    for k, v in raw.items():
        if k.lower() in exclude:
            data[k] = "***REDACTED***"
        else:
            data[k] = _serialise(v)
    return data


def _serialise(v: Any) -> Any:
    from datetime import date, datetime
    from decimal import Decimal
    from enum import Enum

    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float, str)):
        return v
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    if isinstance(v, Enum):
        return v.value
    if isinstance(v, (list, tuple)):
        return [_serialise(i) for i in v]
    if isinstance(v, dict):
        return {k: _serialise(val) for k, val in v.items()}
    return str(v)


def diff_snapshots(before: dict, after: dict) -> list[str]:
    """Return list of field names that changed between two snapshots."""
    all_keys = set(before.keys()) | set(after.keys())
    return [k for k in all_keys if before.get(k) != after.get(k)]


# 
# AuditableMixin
# 

class AuditableMixin:
    """
    Mixin for service classes that want clean audit_log() access.

    Usage in any existing service:

        class PaymentService(AuditableMixin):
            def __init__(self, ...):
                super().__init__()
                ...

            def collect_payment(self, ...):
                before = build_snapshot(payment)
                # ... do work ...
                after = build_snapshot(updated_payment)
                self.audit_log(AuditEntry(
                    action="COLLECT",
                    action_category="PAYMENT",
                    module="payment_service",
                    actor_id=current_user.id,
                    actor_username=current_user.username,
                    owner_id=current_user.id,
                    resource_type="Payment",
                    resource_id=str(payment.id),
                    resource_label=f"Payment: {payment.reference_number}",
                    before_snapshot=before,
                    after_snapshot=after,
                    changed_fields=diff_snapshots(before, after),
                ))
    """

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._audit: AuditService | None = None

    @property
    def _audit_service(self) -> AuditService:
        if self._audit is None:
            self._audit = get_audit_service()
        return self._audit

    def audit_log(self, entry: AuditEntry) -> None:
        """Fire-and-forget audit log. Never raises."""
        try:
            self._audit_service.log(entry)
        except Exception as exc:
            logger.warning("[AuditableMixin] Failed to enqueue audit entry: %s", exc)


# 
# audit_action decorator
# 

def audit_action(
    action: str,
    action_category: str,
    module: str,
    *,
    resource_type: str | None = None,
    severity: str = "INFO",
    # Names of args/kwargs to extract actor_id from (first match wins)
    actor_arg: str = "current_user",
) -> Callable[[F], F]:
    """
    Decorator that auto-logs success/failure for a service method call.

    Only logs the action name and status — does NOT capture
    before/after snapshots (use audit_log() directly for that).

    Example:
        @audit_action("CREATE", "PROPERTY", "property_service")
        def create_property(self, dto, current_user):
            ...
    """
    def decorator(func: F) -> F:
        @functools.wraps(func)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            # Extract actor from positional args or kwargs
            actor = kwargs.get(actor_arg)
            if actor is None:
                import inspect
                sig = inspect.signature(func)
                param_names = list(sig.parameters.keys())
                if actor_arg in param_names:
                    idx = param_names.index(actor_arg)
                    if idx < len(args):
                        actor = args[idx]

            actor_id = getattr(actor, "id", None)
            actor_username = getattr(actor, "username", "system")
            actor_role = getattr(actor, "role", "system")
            if hasattr(actor_role, "value"):
                actor_role = actor_role.value

            status = "SUCCESS"
            error_detail = None

            try:
                result = func(*args, **kwargs)
                return result
            except Exception as exc:
                status = "FAILURE"
                error_detail = str(exc)
                raise
            finally:
                try:
                    get_audit_service().log(AuditEntry(
                        action=action,
                        action_category=action_category,
                        module=module,
                        actor_id=actor_id,
                        actor_username=str(actor_username),
                        actor_role=str(actor_role),
                        owner_id=actor_id,
                        resource_type=resource_type,
                        description=f"{action} via {module}",
                        severity=severity,
                        status=status,
                        extra_metadata={"error": error_detail} if error_detail else None,
                    ))
                except Exception:
                    pass

        return wrapper  # type: ignore
    return decorator


__all__ = [
    "AuditableMixin",
    "audit_action",
    "build_snapshot",
    "diff_snapshots",
]
