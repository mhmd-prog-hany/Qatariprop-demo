"""
infrastructure/database/models/whatsapp_model.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
WhatsApp Business API message tracking model.

Stores every outbound message, its delivery lifecycle,
and links back to the originating domain entity.

نموذج بيانات رسائل واتساب للأعمال
"""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column

from infrastructure.database.base import Base
from infrastructure.database.types import PortableJSONB


class WhatsAppMessageORM(Base):
    """Persisted record of every WhatsApp message sent through QatariProp."""
    __tablename__ = "whatsapp_messages"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)

    #  TENANT SCOPE 
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    #  RECIPIENT 
    recipient_phone: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    recipient_name: Mapped[str] = mapped_column(String(200), nullable=False, default="")
    recipient_type: Mapped[str] = mapped_column(String(30), nullable=False, default="tenant")
    # tenant | owner | admin | custom
    recipient_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    recipient_entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    #  MESSAGE CONTENT 
    template_name: Mapped[str] = mapped_column(String(100), nullable=False)
    template_language: Mapped[str] = mapped_column(String(10), nullable=False, default="ar")
    message_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # RENT_REMINDER | PAYMENT_CONFIRMATION | INVOICE | MAINTENANCE_UPDATE |
    # LEASE_RENEWAL | CONTRACT_EXPIRY | ANNOUNCEMENT | CUSTOM
    message_body: Mapped[str] = mapped_column(Text, nullable=False, default="")
    template_variables: Mapped[dict | None] = mapped_column(PortableJSONB, nullable=True)

    #  TRIGGERING ENTITY 
    related_entity_type: Mapped[str | None] = mapped_column(String(50), nullable=True)
    # Payment, Contract, MaintenanceRequest, Invoice, etc.
    related_entity_id: Mapped[int | None] = mapped_column(Integer, nullable=True)

    #  DELIVERY LIFECYCLE 
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="PENDING", index=True)
    # PENDING | QUEUED | SENT | DELIVERED | READ | FAILED | CANCELLED

    # Provider-side IDs
    provider_message_id: Mapped[str | None] = mapped_column(String(200), nullable=True)
    provider_response: Mapped[dict | None] = mapped_column(PortableJSONB, nullable=True)

    # Retry tracking
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3)
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)
    next_retry_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    # Scheduling
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True, index=True)
    is_scheduled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_bulk: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    bulk_batch_id: Mapped[str | None] = mapped_column(String(100), nullable=True, index=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, nullable=False,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
    )
    sent_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    delivered_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    read_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    failed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    __table_args__ = (
        Index("ix_wa_owner_status", "owner_id", "status"),
        Index("ix_wa_owner_type", "owner_id", "message_type"),
        Index("ix_wa_recipient_phone", "recipient_phone", "created_at"),
        Index("ix_wa_scheduled", "is_scheduled", "scheduled_at"),
        Index("ix_wa_retry", "status", "next_retry_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<WhatsAppMessageORM id={self.id} "
            f"type={self.message_type!r} "
            f"to={self.recipient_phone!r} "
            f"status={self.status!r}>"
        )


class WhatsAppTemplateORM(Base):
    """Managed message templates for WhatsApp Business API."""
    __tablename__ = "whatsapp_templates"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    #  TENANT SCOPE 
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False, index=True)

    #  TEMPLATE IDENTITY 
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    message_type: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    language: Mapped[str] = mapped_column(String(10), nullable=False, default="ar")

    # Content
    body_template: Mapped[str] = mapped_column(Text, nullable=False)
    # Uses {{variable_name}} placeholders
    available_variables: Mapped[list | None] = mapped_column(PortableJSONB, nullable=True)
    # ["tenant_name", "amount", "due_date"] etc.

    # Settings
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_system: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # system templates cannot be deleted, only deactivated

    # Meta
    description: Mapped[str] = mapped_column(String(500), nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    __table_args__ = (
        Index("ix_wa_tmpl_owner_type", "owner_id", "message_type"),
    )

    def __repr__(self) -> str:
        return f"<WhatsAppTemplateORM id={self.id} name={self.name!r} type={self.message_type!r}>"


class WhatsAppSettingsORM(Base):
    """Per-owner WhatsApp integration settings."""
    __tablename__ = "whatsapp_settings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(Integer, nullable=False, unique=True, index=True)

    # Provider credentials (encrypted at app layer before storage)
    phone_number_id: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    business_account_id: Mapped[str] = mapped_column(String(50), nullable=False, default="")
    access_token_encrypted: Mapped[str] = mapped_column(String(1000), nullable=False, default="")
    webhook_verify_token: Mapped[str] = mapped_column(String(200), nullable=False, default="")

    # Feature flags
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rent_reminders_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    payment_confirmations_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    maintenance_updates_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    lease_reminders_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Automation settings
    rent_reminder_days_before: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    lease_expiry_reminder_days: Mapped[int] = mapped_column(Integer, nullable=False, default=30)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime, default=lambda: datetime.now(UTC).replace(tzinfo=None),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime,
        default=lambda: datetime.now(UTC).replace(tzinfo=None),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )

    def __repr__(self) -> str:
        return f"<WhatsAppSettingsORM owner_id={self.owner_id} enabled={self.is_enabled}>"
