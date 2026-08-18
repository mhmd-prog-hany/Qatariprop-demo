"""
infrastructure/database/models/audit_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Audit Log ORM Model for QatariProp.

Immutable by design — records are NEVER updated or deleted.
Optimised for high-volume writes and filtered reads.

سجل التدقيق — نموذج بيانات قاعدة البيانات
"""
from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.database.base import Base
from infrastructure.database.types import PortableJSONB


class AuditLogORM(Base):
    """
    Enterprise audit log record.

    Design principles:
    - NEVER update: records are append-only
    - NEVER delete: use retention policy via archival tables
    - All indexes support common filter combinations
    - JSONB for before/after snapshots (PostgreSQL native)
    """
    __tablename__ = "audit_logs"

    # Primary key — BigInteger for high-volume environments
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    #  WHO 
    actor_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)
    actor_username: Mapped[str] = mapped_column(String(100), nullable=False, default="system")
    actor_role: Mapped[str] = mapped_column(String(30), nullable=False, default="system")
    actor_ip: Mapped[str] = mapped_column(String(45), nullable=False, default="")    # IPv4/IPv6
    actor_user_agent: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    actor_session_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")

    #  TENANT SCOPE 
    owner_id: Mapped[int | None] = mapped_column(Integer, nullable=True, index=True)

    #  WHAT 
    action: Mapped[str] = mapped_column(String(100), nullable=False, index=True)
    # e.g. CREATE, UPDATE, DELETE, LOGIN, LOGOUT, EXPORT, ASSIGN, STATUS_CHANGE

    action_category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # e.g. PROPERTY, TENANT, PAYMENT, CONTRACT, MAINTENANCE, AUTH, SYSTEM

    module: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # e.g. property_service, payment_service, auth_service

    severity: Mapped[str] = mapped_column(String(20), nullable=False, default="INFO", index=True)
    # INFO | WARNING | CRITICAL

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="SUCCESS")
    # SUCCESS | FAILURE | PARTIAL

    #  RESOURCE 
    resource_type: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    # e.g. Property, Tenant, Contract, Payment, MaintenanceRequest, User
    resource_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)
    resource_label: Mapped[str] = mapped_column(String(300), nullable=False, default="")
    # Human-readable label, e.g. "Property: Lusail Villa #LUS-001"

    #  CHANGE PAYLOAD 
    before_snapshot: Mapped[dict | None] = mapped_column(PortableJSONB, nullable=True)
    after_snapshot: Mapped[dict | None] = mapped_column(PortableJSONB, nullable=True)
    changed_fields: Mapped[list | None] = mapped_column(PortableJSONB, nullable=True)
    # List of field names that changed — drives the diff view

    #  CONTEXT 
    request_id: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    description_ar: Mapped[str] = mapped_column(Text, nullable=False, default="")
    extra_metadata: Mapped[dict | None] = mapped_column(PortableJSONB, nullable=True)

    #  TIMESTAMP 
    occurred_at: Mapped[datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        index=True,
    )

    #  COMPOSITE INDEXES for typical query patterns 
    __table_args__ = (
        # Most common: filter by owner + date range
        Index("ix_audit_owner_occurred", "owner_id", "occurred_at"),
        # Filter by category + action
        Index("ix_audit_category_action", "action_category", "action"),
        # Filter by resource type + id (e.g. all changes to Property 42)
        Index("ix_audit_resource", "resource_type", "resource_id"),
        # Filter by actor + date (e.g. what did user 5 do today)
        Index("ix_audit_actor_occurred", "actor_id", "occurred_at"),
        # Severity-based alerting
        Index("ix_audit_severity_occurred", "severity", "occurred_at"),
        # Module-level filtering
        Index("ix_audit_module_occurred", "module", "occurred_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<AuditLogORM id={self.id} "
            f"action={self.action!r} "
            f"actor={self.actor_username!r} "
            f"resource={self.resource_type}/{self.resource_id}>"
        )

    def to_dict(self) -> dict[str, Any]:
        """Safe serialisation — excludes nothing sensitive (no secrets stored here)."""
        return {
            "id": self.id,
            "actor_id": self.actor_id,
            "actor_username": self.actor_username,
            "actor_role": self.actor_role,
            "actor_ip": self.actor_ip,
            "owner_id": self.owner_id,
            "action": self.action,
            "action_category": self.action_category,
            "module": self.module,
            "severity": self.severity,
            "status": self.status,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "resource_label": self.resource_label,
            "before_snapshot": self.before_snapshot,
            "after_snapshot": self.after_snapshot,
            "changed_fields": self.changed_fields,
            "description": self.description,
            "description_ar": self.description_ar,
            "extra_metadata": self.extra_metadata,
            "occurred_at": self.occurred_at.isoformat() if self.occurred_at else None,
        }
