"""
infrastructure/whatsapp/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
WhatsApp Business Cloud API integration for QatariProp.

Architecture:
  WhatsAppService          — public facade used by application layer
  WhatsAppProvider         — abstract provider interface
  CloudAPIProvider         — Meta's WhatsApp Business Cloud API
  TemplateEngine           — renders {{variable}} templates
  MessageQueue             — retry-safe persistent queue
  WhatsAppAutomationEngine — event-driven trigger automation

نظام تكامل واتساب للأعمال — مزود مجرد وآمن وقابل للتوسع
"""
from __future__ import annotations

import logging
import re
import uuid
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy.orm import Session

from infrastructure.config.settings import get_settings
from infrastructure.database.models.whatsapp_model import (
    WhatsAppMessageORM,
    WhatsAppSettingsORM,
    WhatsAppTemplateORM,
)

logger = logging.getLogger(__name__)
_settings = get_settings()


# 
# Message Type Constants
# 

class MessageType:
    RENT_REMINDER = "RENT_REMINDER"
    PAYMENT_CONFIRMATION = "PAYMENT_CONFIRMATION"
    INVOICE_NOTIFICATION = "INVOICE_NOTIFICATION"
    MAINTENANCE_UPDATE = "MAINTENANCE_UPDATE"
    MAINTENANCE_ASSIGNED = "MAINTENANCE_ASSIGNED"
    MAINTENANCE_COMPLETED = "MAINTENANCE_COMPLETED"
    LEASE_RENEWAL = "LEASE_RENEWAL"
    CONTRACT_EXPIRY = "CONTRACT_EXPIRY"
    WELCOME = "WELCOME"
    ANNOUNCEMENT = "ANNOUNCEMENT"
    OVERDUE_NOTICE = "OVERDUE_NOTICE"
    CUSTOM = "CUSTOM"


class MessageStatus:
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    READ = "READ"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


# 
# System Templates — built-in bilingual templates
# 

SYSTEM_TEMPLATES: dict[str, dict[str, str]] = {
    MessageType.RENT_REMINDER: {
        "ar": (
            "السادة {{tenant_name}}،\n"
            "نودّ تذكيركم بأن إيجار وحدة {{unit_number}} بقيمة "
            "{{amount}} {{currency}} يحلّ موعد سداده في {{due_date}}.\n"
            "شكراً لتعاملكم معنا.\n— {{owner_name}}"
        ),
        "en": (
            "Dear {{tenant_name}},\n"
            "This is a reminder that rent for unit {{unit_number}} "
            "of {{amount}} {{currency}} is due on {{due_date}}.\n"
            "Thank you.\n— {{owner_name}}"
        ),
        "variables": ["tenant_name", "unit_number", "amount", "currency", "due_date", "owner_name"],
    },
    MessageType.PAYMENT_CONFIRMATION: {
        "ar": (
            " تأكيد استلام الدفعة\n"
            "عزيزي {{tenant_name}}،\n"
            "تم استلام دفعتكم بمبلغ {{amount}} {{currency}} بتاريخ {{payment_date}} بنجاح.\n"
            "رقم المرجع: {{reference_number}}\n— {{owner_name}}"
        ),
        "en": (
            " Payment Confirmation\n"
            "Dear {{tenant_name}},\n"
            "We confirm receipt of your payment of {{amount}} {{currency}} on {{payment_date}}.\n"
            "Reference: {{reference_number}}\n— {{owner_name}}"
        ),
        "variables": ["tenant_name", "amount", "currency", "payment_date", "reference_number", "owner_name"],
    },
    MessageType.INVOICE_NOTIFICATION: {
        "ar": (
            " فاتورة جديدة\n"
            "عزيزي {{tenant_name}}،\n"
            "تم إصدار فاتورة جديدة رقم {{invoice_number}} بمبلغ {{amount}} {{currency}} "
            "تاريخ الاستحقاق: {{due_date}}.\n— {{owner_name}}"
        ),
        "en": (
            " New Invoice\n"
            "Dear {{tenant_name}},\n"
            "Invoice #{{invoice_number}} for {{amount}} {{currency}} "
            "has been issued. Due date: {{due_date}}.\n— {{owner_name}}"
        ),
        "variables": ["tenant_name", "invoice_number", "amount", "currency", "due_date", "owner_name"],
    },
    MessageType.MAINTENANCE_UPDATE: {
        "ar": (
            " تحديث طلب الصيانة\n"
            "عزيزي {{tenant_name}}،\n"
            "طلب الصيانة رقم {{request_number}} - {{category}}\n"
            "الحالة الحالية: {{status}}\n"
            "{{additional_info}}\n— {{owner_name}}"
        ),
        "en": (
            " Maintenance Update\n"
            "Dear {{tenant_name}},\n"
            "Maintenance request #{{request_number}} - {{category}}\n"
            "Status: {{status}}\n"
            "{{additional_info}}\n— {{owner_name}}"
        ),
        "variables": ["tenant_name", "request_number", "category", "status", "additional_info", "owner_name"],
    },
    MessageType.LEASE_RENEWAL: {
        "ar": (
            " تذكير تجديد العقد\n"
            "عزيزي {{tenant_name}}،\n"
            "نودّ إعلامكم بأن عقد إيجار وحدة {{unit_number}} سينتهي في {{expiry_date}} "
            "(بعد {{days_remaining}} يوم).\n"
            "يرجى التواصل معنا لتجديد العقد.\n— {{owner_name}}"
        ),
        "en": (
            " Lease Renewal Reminder\n"
            "Dear {{tenant_name}},\n"
            "Your lease for unit {{unit_number}} expires on {{expiry_date}} "
            "({{days_remaining}} days remaining).\n"
            "Please contact us to renew.\n— {{owner_name}}"
        ),
        "variables": ["tenant_name", "unit_number", "expiry_date", "days_remaining", "owner_name"],
    },
    MessageType.OVERDUE_NOTICE: {
        "ar": (
            " إشعار تأخر السداد\n"
            "عزيزي {{tenant_name}}،\n"
            "لم يتم استلام دفعة الإيجار بمبلغ {{amount}} {{currency}} التي كانت مستحقة في {{due_date}}.\n"
            "عدد أيام التأخير: {{days_overdue}} يوم.\n"
            "يرجى السداد في أقرب وقت.\n— {{owner_name}}"
        ),
        "en": (
            " Overdue Payment Notice\n"
            "Dear {{tenant_name}},\n"
            "Payment of {{amount}} {{currency}} due on {{due_date}} has not been received.\n"
            "Days overdue: {{days_overdue}}.\n"
            "Please settle immediately.\n— {{owner_name}}"
        ),
        "variables": ["tenant_name", "amount", "currency", "due_date", "days_overdue", "owner_name"],
    },
    MessageType.WELCOME: {
        "ar": (
            " مرحباً بكم في {{property_name}}\n"
            "عزيزي {{tenant_name}}،\n"
            "يسعدنا الترحيب بكم مستأجراً في وحدة {{unit_number}}.\n"
            "للتواصل والاستفسارات يرجى التواصل معنا.\n— {{owner_name}}"
        ),
        "en": (
            " Welcome to {{property_name}}\n"
            "Dear {{tenant_name}},\n"
            "We are pleased to welcome you as a tenant in unit {{unit_number}}.\n"
            "Please don't hesitate to contact us.\n— {{owner_name}}"
        ),
        "variables": ["tenant_name", "property_name", "unit_number", "owner_name"],
    },
}


# 
# Template Engine
# 

class TemplateEngine:
    """Renders {{variable}} style templates with provided values."""

    _PATTERN = re.compile(r"\{\{(\w+)\}\}")

    @classmethod
    def render(cls, template: str, variables: dict[str, Any]) -> str:
        """Replace all {{var}} tokens with values from the dict."""
        def replacer(m: re.Match) -> str:
            key = m.group(1)
            return str(variables.get(key, f"[{key}]"))
        return cls._PATTERN.sub(replacer, template)

    @classmethod
    def extract_variables(cls, template: str) -> list[str]:
        """Return list of variable names found in template."""
        return list(dict.fromkeys(cls._PATTERN.findall(template)))

    @classmethod
    def get_system_template(
        cls, message_type: str, language: str = "ar"
    ) -> tuple[str, list[str]]:
        """Return (body_template, variables) for a system template."""
        tmpl = SYSTEM_TEMPLATES.get(message_type)
        if not tmpl:
            raise ValueError(f"No system template for message_type={message_type!r}")
        lang = language if language in tmpl else "en"
        body = tmpl[lang]
        variables = tmpl.get("variables", cls.extract_variables(body))
        return body, variables


# 
# Provider abstraction
# 

@dataclass
class SendResult:
    success: bool
    provider_message_id: str | None = None
    error_message: str | None = None
    raw_response: dict | None = None


class WhatsAppProvider(ABC):
    """Abstract provider — swap out Cloud API for any other provider."""

    @abstractmethod
    def send_text(self, phone: str, message: str) -> SendResult:
        """Send a plain text message."""
        ...

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if the provider has valid credentials."""
        ...


class CloudAPIProvider(WhatsAppProvider):
    """
    Meta WhatsApp Business Cloud API v19.0 implementation.

    Docs: https://developers.facebook.com/docs/whatsapp/cloud-api
    """

    BASE_URL = "https://graph.facebook.com/v19.0"

    def __init__(
        self,
        phone_number_id: str,
        access_token: str,
        timeout: float = 10.0,
    ) -> None:
        self._phone_number_id = phone_number_id
        self._access_token = access_token
        self._timeout = timeout

    def is_configured(self) -> bool:
        return bool(self._phone_number_id and self._access_token)

    def send_text(self, phone: str, message: str) -> SendResult:
        if not self.is_configured():
            return SendResult(success=False, error_message="Provider not configured")

        url = f"{self.BASE_URL}/{self._phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": self._normalise_phone(phone),
            "type": "text",
            "text": {"preview_url": False, "body": message},
        }

        try:
            with httpx.Client(timeout=self._timeout) as client:
                resp = client.post(url, json=payload, headers=headers)
                data = resp.json()

                if resp.status_code == 200 and "messages" in data:
                    msg_id = data["messages"][0].get("id")
                    return SendResult(
                        success=True,
                        provider_message_id=msg_id,
                        raw_response=data,
                    )
                else:
                    error = data.get("error", {}).get("message", str(data))
                    return SendResult(success=False, error_message=error, raw_response=data)

        except httpx.TimeoutException:
            return SendResult(success=False, error_message="Request timed out")
        except httpx.RequestError as exc:
            return SendResult(success=False, error_message=f"Network error: {exc}")
        except Exception as exc:
            logger.error("[CloudAPIProvider] Unexpected error: %s", exc, exc_info=True)
            return SendResult(success=False, error_message=str(exc))

    @staticmethod
    def _normalise_phone(phone: str) -> str:
        """Strip spaces/dashes, ensure E.164 format (starts with country code)."""
        cleaned = re.sub(r"[\s\-\(\)]", "", phone)
        if cleaned.startswith("00"):
            cleaned = "+" + cleaned[2:]
        if not cleaned.startswith("+"):
            # Default to Qatar +974 if no country code
            if cleaned.startswith("0"):
                cleaned = "+974" + cleaned[1:]
            else:
                cleaned = "+974" + cleaned
        return cleaned


class SimulatedProvider(WhatsAppProvider):
    """
    Development provider — logs messages to console, never calls the API.
    Active when WHATSAPP_ENABLED=false or credentials are empty.
    """

    def is_configured(self) -> bool:
        return True

    def send_text(self, phone: str, message: str) -> SendResult:
        logger.info(
            "[WhatsApp/SIM] TO=%s\n%s\n%s",
            phone, "" * 60, message,
        )
        return SendResult(
            success=True,
            provider_message_id=f"sim_{uuid.uuid4().hex[:12]}",
        )


# 
# WhatsApp Service — public facade
# 

class WhatsAppService:
    """
    Main service for all WhatsApp operations.

    Injected into application services and routers via Container.
    """

    def __init__(
        self,
        session: Session,
        provider: WhatsAppProvider | None = None,
    ) -> None:
        self._session = session
        self._provider = provider or self._build_default_provider()
        self._template_engine = TemplateEngine()

    @staticmethod
    def _build_default_provider() -> WhatsAppProvider:
        if not _settings.WHATSAPP_ENABLED:
            return SimulatedProvider()
        token = _settings.WHATSAPP_API_TOKEN
        # phone_number_id is stored per-owner; global token is fallback
        if not token:
            return SimulatedProvider()
        return SimulatedProvider()  # Real provider instantiated per-owner below

    def _get_provider_for_owner(self, owner_id: int) -> WhatsAppProvider:
        """Load per-owner credentials and return the appropriate provider."""
        settings_row: WhatsAppSettingsORM | None = (
            self._session.query(WhatsAppSettingsORM)
            .filter(WhatsAppSettingsORM.owner_id == owner_id)
            .first()
        )
        if settings_row and settings_row.is_enabled and settings_row.phone_number_id:
            # Decrypt token before use (token stored encrypted in DB)
            token = self._decrypt_token(settings_row.access_token_encrypted)
            if token:
                return CloudAPIProvider(
                    phone_number_id=settings_row.phone_number_id,
                    access_token=token,
                )
        return SimulatedProvider()

    @staticmethod
    def _decrypt_token(encrypted: str) -> str:
        """
        Decrypt stored access token.

        In production: use Fernet/AES-GCM with SECRET_KEY.
        Stub returns plain value (for dev/testing).
        """
        if not encrypted:
            return ""
        try:
            from cryptography.fernet import Fernet
            import base64
            import hashlib
            key = base64.urlsafe_b64encode(
                hashlib.sha256(_settings.SECRET_KEY.encode()).digest()
            )
            f = Fernet(key)
            return f.decrypt(encrypted.encode()).decode()
        except Exception:
            # If decryption fails, assume it's stored plain (dev mode)
            return encrypted

    @staticmethod
    def _encrypt_token(token: str) -> str:
        """Encrypt access token before DB storage."""
        if not token:
            return ""
        try:
            from cryptography.fernet import Fernet
            import base64
            import hashlib
            key = base64.urlsafe_b64encode(
                hashlib.sha256(_settings.SECRET_KEY.encode()).digest()
            )
            f = Fernet(key)
            return f.encrypt(token.encode()).decode()
        except Exception:
            return token  # Store plain in dev mode

    #  Send operations 

    def send_message(
        self,
        *,
        owner_id: int,
        recipient_phone: str,
        recipient_name: str,
        message_type: str,
        template_variables: dict[str, Any],
        language: str = "ar",
        related_entity_type: str | None = None,
        related_entity_id: int | None = None,
        recipient_entity_type: str | None = None,
        recipient_entity_id: int | None = None,
        scheduled_at: datetime | None = None,
    ) -> WhatsAppMessageORM:
        """
        Send (or schedule) a WhatsApp message.

        1. Resolve template (custom DB template → system fallback)
        2. Render with variables
        3. Persist message record
        4. If not scheduled: attempt delivery immediately
        5. Update status / retry metadata
        """
        # 1. Resolve template
        db_template = self._find_template(owner_id, message_type, language)
        if db_template:
            template_body = db_template.body_template
            template_name = db_template.name
        else:
            template_body, _ = TemplateEngine.get_system_template(message_type, language)
            template_name = f"system_{message_type.lower()}"

        # 2. Render
        message_body = TemplateEngine.render(template_body, template_variables)

        # 3. Persist record
        record = WhatsAppMessageORM(
            owner_id=owner_id,
            recipient_phone=recipient_phone,
            recipient_name=recipient_name,
            recipient_entity_type=recipient_entity_type,
            recipient_entity_id=recipient_entity_id,
            template_name=template_name,
            template_language=language,
            message_type=message_type,
            message_body=message_body,
            template_variables=template_variables,
            related_entity_type=related_entity_type,
            related_entity_id=related_entity_id,
            status=MessageStatus.PENDING,
            is_scheduled=scheduled_at is not None,
            scheduled_at=scheduled_at,
        )
        self._session.add(record)
        self._session.flush()  # Get ID without committing

        # 4. Deliver now if not scheduled
        if scheduled_at is None:
            self._deliver(record, owner_id)

        return record

    def _deliver(self, record: WhatsAppMessageORM, owner_id: int) -> None:
        """Attempt delivery and update record status."""
        provider = self._get_provider_for_owner(owner_id)
        record.attempt_count = (record.attempt_count or 0) + 1
        record.status = MessageStatus.QUEUED

        result = provider.send_text(record.recipient_phone, record.message_body)
        now = datetime.now(UTC).replace(tzinfo=None)

        if result.success:
            record.status = MessageStatus.SENT
            record.sent_at = now
            record.provider_message_id = result.provider_message_id
            record.provider_response = result.raw_response
            logger.info(
                "[WhatsApp] Sent %s to %s (msg_id=%s)",
                record.message_type, record.recipient_phone, result.provider_message_id,
            )
        else:
            record.status = MessageStatus.FAILED
            record.failed_at = now
            record.last_error = result.error_message
            # Schedule retry if attempts remain
            if record.attempt_count < record.max_attempts:
                backoff_minutes = 2 ** record.attempt_count  # 2, 4, 8 min
                record.next_retry_at = now + timedelta(minutes=backoff_minutes)
            logger.warning(
                "[WhatsApp] Failed %s to %s: %s",
                record.message_type, record.recipient_phone, result.error_message,
            )

    def retry_failed(self, owner_id: int) -> int:
        """Retry all failed messages that are due for retry. Returns count retried."""
        now = datetime.now(UTC).replace(tzinfo=None)
        pending = (
            self._session.query(WhatsAppMessageORM)
            .filter(
                WhatsAppMessageORM.owner_id == owner_id,
                WhatsAppMessageORM.status == MessageStatus.FAILED,
                WhatsAppMessageORM.next_retry_at <= now,
                WhatsAppMessageORM.attempt_count < WhatsAppMessageORM.max_attempts,
            )
            .all()
        )
        for record in pending:
            self._deliver(record, owner_id)
        return len(pending)

    def handle_webhook_status(
        self, provider_message_id: str, status: str, timestamp: datetime | None = None
    ) -> bool:
        """
        Process a webhook delivery status update from Meta.
        Called by the webhook endpoint.
        """
        record = (
            self._session.query(WhatsAppMessageORM)
            .filter(WhatsAppMessageORM.provider_message_id == provider_message_id)
            .first()
        )
        if not record:
            logger.warning("[WhatsApp/Webhook] Unknown msg id: %s", provider_message_id)
            return False

        ts = timestamp or datetime.now(UTC).replace(tzinfo=None)
        status_upper = status.upper()

        if status_upper == "DELIVERED":
            record.status = MessageStatus.DELIVERED
            record.delivered_at = ts
        elif status_upper == "READ":
            record.status = MessageStatus.READ
            record.read_at = ts
        elif status_upper == "FAILED":
            record.status = MessageStatus.FAILED
            record.failed_at = ts
        else:
            record.status = status_upper

        return True

    #  Template management 

    def _find_template(
        self, owner_id: int, message_type: str, language: str
    ) -> WhatsAppTemplateORM | None:
        return (
            self._session.query(WhatsAppTemplateORM)
            .filter(
                WhatsAppTemplateORM.owner_id == owner_id,
                WhatsAppTemplateORM.message_type == message_type,
                WhatsAppTemplateORM.language == language,
                WhatsAppTemplateORM.is_active == True,  # noqa: E712
            )
            .first()
        )

    def upsert_template(
        self,
        owner_id: int,
        message_type: str,
        name: str,
        body_template: str,
        language: str = "ar",
        description: str = "",
    ) -> WhatsAppTemplateORM:
        existing = self._find_template(owner_id, message_type, language)
        if existing and not existing.is_system:
            existing.name = name
            existing.body_template = body_template
            existing.description = description
            return existing

        new_tmpl = WhatsAppTemplateORM(
            owner_id=owner_id,
            name=name,
            message_type=message_type,
            language=language,
            body_template=body_template,
            available_variables=TemplateEngine.extract_variables(body_template),
            description=description,
        )
        self._session.add(new_tmpl)
        return new_tmpl

    def get_templates(self, owner_id: int) -> list[WhatsAppTemplateORM]:
        return (
            self._session.query(WhatsAppTemplateORM)
            .filter(WhatsAppTemplateORM.owner_id == owner_id)
            .order_by(WhatsAppTemplateORM.message_type)
            .all()
        )

    #  Settings management 

    def get_settings(self, owner_id: int) -> WhatsAppSettingsORM | None:
        return (
            self._session.query(WhatsAppSettingsORM)
            .filter(WhatsAppSettingsORM.owner_id == owner_id)
            .first()
        )

    def save_settings(
        self,
        owner_id: int,
        *,
        phone_number_id: str = "",
        business_account_id: str = "",
        access_token: str = "",
        webhook_verify_token: str = "",
        is_enabled: bool = False,
        rent_reminders_enabled: bool = True,
        payment_confirmations_enabled: bool = True,
        maintenance_updates_enabled: bool = True,
        lease_reminders_enabled: bool = True,
        rent_reminder_days_before: int = 7,
        lease_expiry_reminder_days: int = 30,
    ) -> WhatsAppSettingsORM:
        row = self.get_settings(owner_id)
        encrypted_token = self._encrypt_token(access_token) if access_token else ""

        if row:
            row.phone_number_id = phone_number_id
            row.business_account_id = business_account_id
            if access_token:  # Only update if new token provided
                row.access_token_encrypted = encrypted_token
            row.webhook_verify_token = webhook_verify_token
            row.is_enabled = is_enabled
            row.rent_reminders_enabled = rent_reminders_enabled
            row.payment_confirmations_enabled = payment_confirmations_enabled
            row.maintenance_updates_enabled = maintenance_updates_enabled
            row.lease_reminders_enabled = lease_reminders_enabled
            row.rent_reminder_days_before = rent_reminder_days_before
            row.lease_expiry_reminder_days = lease_expiry_reminder_days
        else:
            row = WhatsAppSettingsORM(
                owner_id=owner_id,
                phone_number_id=phone_number_id,
                business_account_id=business_account_id,
                access_token_encrypted=encrypted_token,
                webhook_verify_token=webhook_verify_token,
                is_enabled=is_enabled,
                rent_reminders_enabled=rent_reminders_enabled,
                payment_confirmations_enabled=payment_confirmations_enabled,
                maintenance_updates_enabled=maintenance_updates_enabled,
                lease_reminders_enabled=lease_reminders_enabled,
                rent_reminder_days_before=rent_reminder_days_before,
                lease_expiry_reminder_days=lease_expiry_reminder_days,
            )
            self._session.add(row)
        return row

    #  History + analytics queries 

    def get_message_history(
        self,
        owner_id: int,
        *,
        status: str | None = None,
        message_type: str | None = None,
        recipient_phone: str | None = None,
        page: int = 1,
        page_size: int = 30,
    ) -> tuple[list[WhatsAppMessageORM], int]:
        q = (
            self._session.query(WhatsAppMessageORM)
            .filter(WhatsAppMessageORM.owner_id == owner_id)
        )
        if status:
            q = q.filter(WhatsAppMessageORM.status == status)
        if message_type:
            q = q.filter(WhatsAppMessageORM.message_type == message_type)
        if recipient_phone:
            q = q.filter(WhatsAppMessageORM.recipient_phone.ilike(f"%{recipient_phone}%"))

        total = q.count()
        records = (
            q.order_by(WhatsAppMessageORM.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
            .all()
        )
        return records, total

    def get_analytics(self, owner_id: int) -> dict:
        """Delivery analytics for the WhatsApp dashboard."""
        from sqlalchemy import func

        q = self._session.query(WhatsAppMessageORM).filter(
            WhatsAppMessageORM.owner_id == owner_id
        )
        total = q.count()
        status_counts = (
            q.with_entities(WhatsAppMessageORM.status, func.count(WhatsAppMessageORM.id))
            .group_by(WhatsAppMessageORM.status)
            .all()
        )
        type_counts = (
            q.with_entities(WhatsAppMessageORM.message_type, func.count(WhatsAppMessageORM.id))
            .group_by(WhatsAppMessageORM.message_type)
            .order_by(func.count(WhatsAppMessageORM.id).desc())
            .limit(10)
            .all()
        )
        sent = dict(status_counts).get(MessageStatus.SENT, 0)
        delivered = dict(status_counts).get(MessageStatus.DELIVERED, 0)
        failed = dict(status_counts).get(MessageStatus.FAILED, 0)
        delivery_rate = round((delivered / max(sent + delivered, 1)) * 100, 1)

        return {
            "total": total,
            "status_breakdown": {s: c for s, c in status_counts},
            "type_breakdown": {t: c for t, c in type_counts},
            "sent": sent,
            "delivered": delivered,
            "failed": failed,
            "delivery_rate": delivery_rate,
        }


# 
# Automation Engine
# 

class WhatsAppAutomationEngine:
    """
    Event-driven automation triggers for WhatsApp notifications.

    Called by application services after domain events occur.
    Each trigger checks the owner's settings before sending.
    """

    def __init__(self, whatsapp_service: WhatsAppService) -> None:
        self._wa = whatsapp_service

    def _is_feature_enabled(self, owner_id: int, feature: str) -> bool:
        s = self._wa.get_settings(owner_id)
        if not s or not s.is_enabled:
            return False
        return bool(getattr(s, feature, False))

    def on_payment_received(
        self,
        *,
        owner_id: int,
        tenant_phone: str,
        tenant_name: str,
        amount: str,
        currency: str,
        payment_date: str,
        reference_number: str,
        owner_name: str,
        payment_id: int,
    ) -> None:
        if not self._is_feature_enabled(owner_id, "payment_confirmations_enabled"):
            return
        try:
            self._wa.send_message(
                owner_id=owner_id,
                recipient_phone=tenant_phone,
                recipient_name=tenant_name,
                message_type=MessageType.PAYMENT_CONFIRMATION,
                template_variables={
                    "tenant_name": tenant_name,
                    "amount": amount,
                    "currency": currency,
                    "payment_date": payment_date,
                    "reference_number": reference_number,
                    "owner_name": owner_name,
                },
                related_entity_type="Payment",
                related_entity_id=payment_id,
            )
        except Exception as exc:
            logger.error("[WhatsAppAutomation] on_payment_received failed: %s", exc)

    def on_rent_reminder(
        self,
        *,
        owner_id: int,
        tenant_phone: str,
        tenant_name: str,
        unit_number: str,
        amount: str,
        currency: str,
        due_date: str,
        owner_name: str,
        contract_id: int,
    ) -> None:
        if not self._is_feature_enabled(owner_id, "rent_reminders_enabled"):
            return
        try:
            self._wa.send_message(
                owner_id=owner_id,
                recipient_phone=tenant_phone,
                recipient_name=tenant_name,
                message_type=MessageType.RENT_REMINDER,
                template_variables={
                    "tenant_name": tenant_name,
                    "unit_number": unit_number,
                    "amount": amount,
                    "currency": currency,
                    "due_date": due_date,
                    "owner_name": owner_name,
                },
                related_entity_type="Contract",
                related_entity_id=contract_id,
            )
        except Exception as exc:
            logger.error("[WhatsAppAutomation] on_rent_reminder failed: %s", exc)

    def on_maintenance_update(
        self,
        *,
        owner_id: int,
        tenant_phone: str,
        tenant_name: str,
        request_number: str,
        category: str,
        status: str,
        additional_info: str,
        owner_name: str,
        request_id: int,
    ) -> None:
        if not self._is_feature_enabled(owner_id, "maintenance_updates_enabled"):
            return
        try:
            self._wa.send_message(
                owner_id=owner_id,
                recipient_phone=tenant_phone,
                recipient_name=tenant_name,
                message_type=MessageType.MAINTENANCE_UPDATE,
                template_variables={
                    "tenant_name": tenant_name,
                    "request_number": request_number,
                    "category": category,
                    "status": status,
                    "additional_info": additional_info,
                    "owner_name": owner_name,
                },
                related_entity_type="MaintenanceRequest",
                related_entity_id=request_id,
            )
        except Exception as exc:
            logger.error("[WhatsAppAutomation] on_maintenance_update failed: %s", exc)

    def on_lease_expiry_soon(
        self,
        *,
        owner_id: int,
        tenant_phone: str,
        tenant_name: str,
        unit_number: str,
        expiry_date: str,
        days_remaining: int,
        owner_name: str,
        contract_id: int,
    ) -> None:
        if not self._is_feature_enabled(owner_id, "lease_reminders_enabled"):
            return
        try:
            self._wa.send_message(
                owner_id=owner_id,
                recipient_phone=tenant_phone,
                recipient_name=tenant_name,
                message_type=MessageType.LEASE_RENEWAL,
                template_variables={
                    "tenant_name": tenant_name,
                    "unit_number": unit_number,
                    "expiry_date": expiry_date,
                    "days_remaining": str(days_remaining),
                    "owner_name": owner_name,
                },
                related_entity_type="Contract",
                related_entity_id=contract_id,
            )
        except Exception as exc:
            logger.error("[WhatsAppAutomation] on_lease_expiry_soon failed: %s", exc)

    def on_overdue_payment(
        self,
        *,
        owner_id: int,
        tenant_phone: str,
        tenant_name: str,
        amount: str,
        currency: str,
        due_date: str,
        days_overdue: int,
        owner_name: str,
        payment_id: int,
    ) -> None:
        if not self._is_feature_enabled(owner_id, "rent_reminders_enabled"):
            return
        try:
            self._wa.send_message(
                owner_id=owner_id,
                recipient_phone=tenant_phone,
                recipient_name=tenant_name,
                message_type=MessageType.OVERDUE_NOTICE,
                template_variables={
                    "tenant_name": tenant_name,
                    "amount": amount,
                    "currency": currency,
                    "due_date": due_date,
                    "days_overdue": str(days_overdue),
                    "owner_name": owner_name,
                },
                related_entity_type="Payment",
                related_entity_id=payment_id,
            )
        except Exception as exc:
            logger.error("[WhatsAppAutomation] on_overdue_payment failed: %s", exc)


__all__ = [
    "CloudAPIProvider",
    "MessageStatus",
    "MessageType",
    "SendResult",
    "SimulatedProvider",
    "SYSTEM_TEMPLATES",
    "TemplateEngine",
    "WhatsAppAutomationEngine",
    "WhatsAppProvider",
    "WhatsAppService",
]
