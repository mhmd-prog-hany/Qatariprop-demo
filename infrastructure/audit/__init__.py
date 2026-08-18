"""
infrastructure/audit/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Audit Log Service for QatariProp.

Design:
  - Non-blocking: uses background thread queue so audit writes
    never slow down the main request path
  - Structured: typed AuditEntry dataclass, never raw strings
  - Context-aware: reads TenantContext automatically
  - Tamper-resistant: no UPDATE/DELETE methods exposed
  - Sensitive-field filtering: passwords/tokens are stripped
    before any snapshot is persisted

سجل التدقيق المؤسسي — غير محجوب وآمن وقابل للتوسع
"""
from __future__ import annotations

import logging
import queue
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from infrastructure.database.base import SessionFactory
from infrastructure.database.models.audit_model import AuditLogORM

logger = logging.getLogger(__name__)

#  Sensitive field names — NEVER persisted in snapshots 
_SENSITIVE_FIELDS = frozenset({
    "password", "password_hash", "hashed_password",
    "token", "access_token", "refresh_token", "api_key",
    "secret", "secret_key", "private_key",
    "credit_card", "card_number", "cvv",
    "national_id",  # PII — mask in snapshots
})


def _sanitise_snapshot(data: dict | None) -> dict | None:
    """Remove or mask sensitive fields from a before/after snapshot."""
    if data is None:
        return None
    cleaned = {}
    for k, v in data.items():
        if k.lower() in _SENSITIVE_FIELDS:
            cleaned[k] = "***REDACTED***"
        elif isinstance(v, dict):
            cleaned[k] = _sanitise_snapshot(v)
        else:
            cleaned[k] = v
    return cleaned


#  Audit Entry dataclass 


@dataclass
class AuditEntry:
    """
    Fully-typed audit record ready for persistence.

    All fields have safe defaults so callers only specify what matters.
    """
    # What happened
    action: str                          # CREATE | UPDATE | DELETE | LOGIN | etc.
    action_category: str                 # PROPERTY | TENANT | PAYMENT | AUTH | SYSTEM
    module: str                          # service/router name, e.g. "property_service"
    description: str = ""
    description_ar: str = ""

    # Who
    actor_id: int | None = None
    actor_username: str = "system"
    actor_role: str = "system"
    actor_ip: str = ""
    actor_user_agent: str = ""
    actor_session_id: str = ""

    # Tenant scope
    owner_id: int | None = None

    # Resource affected
    resource_type: str | None = None
    resource_id: str | None = None
    resource_label: str = ""

    # Change payload
    before_snapshot: dict | None = None
    after_snapshot: dict | None = None
    changed_fields: list[str] | None = None

    # Classification
    severity: str = "INFO"      # INFO | WARNING | CRITICAL
    status: str = "SUCCESS"     # SUCCESS | FAILURE | PARTIAL

    # Context
    request_id: str = ""
    extra_metadata: dict | None = None

    # Timestamp (auto-set)
    occurred_at: datetime = field(default_factory=lambda: datetime.now(UTC).replace(tzinfo=None))


#  Background Writer 


class _AuditWriter(threading.Thread):
    """
    Background daemon thread that drains the audit queue.

    Writes in micro-batches to reduce DB round-trips.
    Never raises — a failed audit write MUST NOT crash the main app.
    """

    BATCH_SIZE = 50
    DRAIN_INTERVAL = 2.0  # seconds to wait for batch to fill

    def __init__(self, q: queue.Queue) -> None:
        super().__init__(daemon=True, name="audit-writer")
        self._queue = q
        self._stop_event = threading.Event()

    def run(self) -> None:
        logger.info("[AuditWriter] Background writer started")
        while not self._stop_event.is_set():
            batch: list[AuditEntry] = []
            try:
                # Block up to DRAIN_INTERVAL to collect a batch
                entry = self._queue.get(timeout=self.DRAIN_INTERVAL)
                batch.append(entry)
                # Drain up to BATCH_SIZE more without blocking
                while len(batch) < self.BATCH_SIZE:
                    try:
                        batch.append(self._queue.get_nowait())
                    except queue.Empty:
                        break
                self._flush(batch)
            except queue.Empty:
                continue
            except Exception as exc:
                logger.error("[AuditWriter] Unexpected error: %s", exc, exc_info=True)

    def _flush(self, entries: list[AuditEntry]) -> None:
        if not entries:
            return
        try:
            session: Session = SessionFactory()
            try:
                orm_records = [_entry_to_orm(e) for e in entries]
                session.add_all(orm_records)
                session.commit()
                logger.debug("[AuditWriter] Flushed %d audit records", len(entries))
            except Exception as exc:
                session.rollback()
                logger.error("[AuditWriter] DB flush failed: %s", exc, exc_info=True)
            finally:
                session.close()
        except Exception as exc:
            logger.error("[AuditWriter] Session creation failed: %s", exc, exc_info=True)

    def stop(self) -> None:
        self._stop_event.set()


def _entry_to_orm(entry: AuditEntry) -> AuditLogORM:
    return AuditLogORM(
        actor_id=entry.actor_id,
        actor_username=entry.actor_username,
        actor_role=entry.actor_role,
        actor_ip=entry.actor_ip,
        actor_user_agent=entry.actor_user_agent,
        actor_session_id=entry.actor_session_id,
        owner_id=entry.owner_id,
        action=entry.action,
        action_category=entry.action_category,
        module=entry.module,
        severity=entry.severity,
        status=entry.status,
        resource_type=entry.resource_type,
        resource_id=str(entry.resource_id) if entry.resource_id is not None else None,
        resource_label=entry.resource_label,
        before_snapshot=_sanitise_snapshot(entry.before_snapshot),
        after_snapshot=_sanitise_snapshot(entry.after_snapshot),
        changed_fields=entry.changed_fields,
        request_id=entry.request_id,
        description=entry.description,
        description_ar=entry.description_ar,
        extra_metadata=entry.extra_metadata,
        occurred_at=entry.occurred_at,
    )


#  Public AuditService 


class AuditService:
    """
    Public interface for all audit logging in QatariProp.

    Usage (in any service/router):

        audit = AuditService.get_instance()
        audit.log(AuditEntry(
            action="CREATE",
            action_category="PROPERTY",
            module="property_service",
            actor_id=current_user.id,
            actor_username=current_user.username,
            ...
        ))

    Log calls are non-blocking — they enqueue and return immediately.
    """

    _instance: AuditService | None = None
    _lock = threading.Lock()

    def __init__(self, queue_size: int = 5000) -> None:
        self._queue: queue.Queue[AuditEntry] = queue.Queue(maxsize=queue_size)
        self._writer = _AuditWriter(self._queue)
        self._writer.start()
        logger.info("[AuditService] Initialised with queue_size=%d", queue_size)

    @classmethod
    def get_instance(cls) -> AuditService:
        """Singleton accessor — thread-safe."""
        if cls._instance is None:
            with cls._lock:
                if cls._instance is None:
                    cls._instance = cls()
        return cls._instance

    def log(self, entry: AuditEntry) -> None:
        """
        Enqueue an audit entry for async persistence.

        Never raises — if the queue is full, logs a warning and continues.
        """
        try:
            self._queue.put_nowait(entry)
        except queue.Full:
            logger.warning(
                "[AuditService] Queue full — dropping audit entry: action=%s resource=%s/%s",
                entry.action, entry.resource_type, entry.resource_id,
            )

    def log_from_request(
        self,
        request,
        actor,
        action: str,
        action_category: str,
        module: str,
        description: str = "",
        description_ar: str = "",
        resource_type: str | None = None,
        resource_id: Any = None,
        resource_label: str = "",
        before_snapshot: dict | None = None,
        after_snapshot: dict | None = None,
        changed_fields: list[str] | None = None,
        severity: str = "INFO",
        status: str = "SUCCESS",
        extra_metadata: dict | None = None,
    ) -> None:
        """
        Convenience method that reads IP/UA/session from a FastAPI Request object.
        """
        actor_id = getattr(actor, "id", None)
        actor_username = getattr(actor, "username", "system")
        actor_role = getattr(actor, "role", "system")
        if hasattr(actor_role, "value"):
            actor_role = actor_role.value

        ip = ""
        ua = ""
        session_id = ""
        request_id = ""
        owner_id = None

        if request is not None:
            # Client IP — handle X-Forwarded-For proxy chains
            forwarded = request.headers.get("X-Forwarded-For", "")
            ip = forwarded.split(",")[0].strip() if forwarded else str(request.client.host if request.client else "")
            ua = request.headers.get("User-Agent", "")[:500]
            session_id = str(request.session.get("user_id", "")) if hasattr(request, "session") else ""
            request_id = request.headers.get("X-Request-ID", "")
            owner_id = request.session.get("owner_id") if hasattr(request, "session") else None

        entry = AuditEntry(
            action=action,
            action_category=action_category,
            module=module,
            description=description,
            description_ar=description_ar,
            actor_id=actor_id,
            actor_username=actor_username,
            actor_role=str(actor_role),
            actor_ip=ip,
            actor_user_agent=ua,
            actor_session_id=session_id,
            owner_id=owner_id if owner_id is not None else actor_id,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            resource_label=resource_label,
            before_snapshot=before_snapshot,
            after_snapshot=after_snapshot,
            changed_fields=changed_fields,
            severity=severity,
            status=status,
            request_id=request_id,
            extra_metadata=extra_metadata,
        )
        self.log(entry)

    #  Query interface (for AuditRepository) 

    def query(
        self,
        session: Session,
        *,
        owner_id: int | None = None,
        actor_id: int | None = None,
        action_category: str | None = None,
        action: str | None = None,
        module: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        severity: str | None = None,
        status: str | None = None,
        date_from: datetime | None = None,
        date_to: datetime | None = None,
        search: str | None = None,
        page: int = 1,
        page_size: int = 50,
        is_admin: bool = False,
    ) -> tuple[list[AuditLogORM], int]:
        """
        Paginated, filtered query of audit log records.

        Returns (records, total_count).
        """
        q = session.query(AuditLogORM)

        # Tenant isolation — non-admins only see their own records
        if not is_admin and owner_id is not None:
            q = q.filter(AuditLogORM.owner_id == owner_id)

        if actor_id is not None:
            q = q.filter(AuditLogORM.actor_id == actor_id)
        if action_category:
            q = q.filter(AuditLogORM.action_category == action_category)
        if action:
            q = q.filter(AuditLogORM.action == action)
        if module:
            q = q.filter(AuditLogORM.module == module)
        if resource_type:
            q = q.filter(AuditLogORM.resource_type == resource_type)
        if resource_id:
            q = q.filter(AuditLogORM.resource_id == resource_id)
        if severity:
            q = q.filter(AuditLogORM.severity == severity)
        if status:
            q = q.filter(AuditLogORM.status == status)
        if date_from:
            q = q.filter(AuditLogORM.occurred_at >= date_from)
        if date_to:
            q = q.filter(AuditLogORM.occurred_at <= date_to)
        if search:
            pattern = f"%{search}%"
            q = q.filter(
                AuditLogORM.description.ilike(pattern)
                | AuditLogORM.actor_username.ilike(pattern)
                | AuditLogORM.resource_label.ilike(pattern)
            )

        total = q.count()
        offset = (page - 1) * page_size
        records = (
            q.order_by(AuditLogORM.occurred_at.desc())
            .offset(offset)
            .limit(page_size)
            .all()
        )
        return records, total

    def get_by_id(self, session: Session, audit_id: int) -> AuditLogORM | None:
        return session.query(AuditLogORM).filter(AuditLogORM.id == audit_id).first()

    def get_stats(
        self, session: Session, owner_id: int | None, is_admin: bool = False
    ) -> dict:
        """Return aggregate statistics for the audit dashboard."""
        from sqlalchemy import func

        q = session.query(AuditLogORM)
        if not is_admin and owner_id is not None:
            q = q.filter(AuditLogORM.owner_id == owner_id)

        total = q.count()
        critical_count = q.filter(AuditLogORM.severity == "CRITICAL").count()
        failure_count = q.filter(AuditLogORM.status == "FAILURE").count()

        # Actions breakdown
        category_counts = (
            q.with_entities(AuditLogORM.action_category, func.count(AuditLogORM.id))
            .group_by(AuditLogORM.action_category)
            .all()
        )

        return {
            "total": total,
            "critical_count": critical_count,
            "failure_count": failure_count,
            "categories": {cat: cnt for cat, cnt in category_counts},
        }


#  Module-level singleton convenience 

def get_audit_service() -> AuditService:
    """FastAPI-friendly accessor — returns the process-level AuditService."""
    return AuditService.get_instance()


__all__ = [
    "AuditEntry",
    "AuditService",
    "get_audit_service",
]

from infrastructure.audit.hooks import AuditableMixin, audit_action, build_snapshot, diff_snapshots

__all__ += [
    'AuditableMixin',
    'audit_action',
    'build_snapshot',
    'diff_snapshots',
]

