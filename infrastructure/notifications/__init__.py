"""
infrastructure/notifications/__init__.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Notification service with console simulation and extensible adapters.
خدمة الإشعارات مع محاكاة وحدة التحكم ونقاط توسعة سهلة.
"""

from __future__ import annotations

import logging
from abc import ABC, abstractmethod
from datetime import UTC, datetime

from rich.console import Console
from rich.panel import Panel

from domain.models.enums import NotificationChannel, NotificationType
from infrastructure.config.settings import get_settings

logger = logging.getLogger(__name__)
_settings = get_settings()
_console = Console()


# ---------------------------------------------------------------------------
# Notification model
# ---------------------------------------------------------------------------


class Notification:
    """Represents a single notification to be delivered."""

    def __init__(
        self,
        recipient_name: str,
        recipient_contact: str,
        notification_type: NotificationType,
        message_en: str,
        message_ar: str,
        channel: NotificationChannel = NotificationChannel.CONSOLE,
        metadata: dict | None = None,
    ) -> None:
        self.recipient_name = recipient_name
        self.recipient_contact = recipient_contact
        self.notification_type = notification_type
        self.message_en = message_en
        self.message_ar = message_ar
        self.channel = channel
        self.metadata = metadata or {}
        self.created_at = datetime.now(UTC).replace(tzinfo=None)
        self.sent = False
        self.error: str | None = None


# ---------------------------------------------------------------------------
# Base adapter
# ---------------------------------------------------------------------------


class BaseNotificationAdapter(ABC):
    """Abstract notification adapter. Implement for each channel."""

    @property
    @abstractmethod
    def channel(self) -> NotificationChannel:
        ...

    @abstractmethod
    def send(self, notification: Notification) -> bool:
        """
        Send a notification.

        Returns:
            True if sent successfully, False otherwise.
        """
        ...

    @abstractmethod
    def is_available(self) -> bool:
        """Check if this channel is configured and available."""
        ...


# ---------------------------------------------------------------------------
# Console (simulation) adapter
# ---------------------------------------------------------------------------


class ConsoleNotificationAdapter(BaseNotificationAdapter):
    """
    Console-based notification adapter.

    Prints notifications to the terminal with rich formatting.
    Used as default/fallback when real channels aren't configured.

    محاكاة الإشعارات في وحدة التحكم — الافتراضي عند عدم تكوين القنوات الحقيقية.
    """

    @property
    def channel(self) -> NotificationChannel:
        return NotificationChannel.CONSOLE

    def send(self, notification: Notification) -> bool:
        try:
            lang = _settings.APP_LANG
            message = notification.message_ar if lang == "ar" else notification.message_en

            _console.print(
                Panel(
                    f"[bold cyan] {notification.notification_type.label_ar if lang == 'ar' else notification.notification_type.label_en}[/bold cyan]\n\n"
                    f"[white]{message}[/white]\n\n"
                    f"[dim]To: {notification.recipient_name} ({notification.recipient_contact})[/dim]",
                    title="[yellow] Notification / إشعار[/yellow]",
                    border_style="yellow",
                )
            )
            notification.sent = True
            return True
        except Exception as e:
            notification.error = str(e)
            logger.error("Console notification failed: %s", e)
            return False

    def is_available(self) -> bool:
        return True


# ---------------------------------------------------------------------------
# WhatsApp adapter (stub — real implementation via API)
# ---------------------------------------------------------------------------


class WhatsAppNotificationAdapter(BaseNotificationAdapter):
    """
    WhatsApp notification adapter.

    Stub implementation that logs the attempt and simulates sending.
    Replace with real WhatsApp Business API calls for production.

    تنفيذ واجهة WhatsApp — يحاكي الإرسال حالياً. استبدله بـ API حقيقي للإنتاج.
    """

    @property
    def channel(self) -> NotificationChannel:
        return NotificationChannel.WHATSAPP

    def send(self, notification: Notification) -> bool:
        if not _settings.WHATSAPP_ENABLED:
            logger.debug("WhatsApp disabled; falling back to console")
            return False

        # In production, call WhatsApp Business API here:
        # import httpx
        # response = httpx.post(
        #     _settings.WHATSAPP_API_URL,
        #     headers={"Authorization": f"Bearer {_settings.WHATSAPP_API_TOKEN}"},
        #     json={
        #         "to": notification.recipient_contact,
        #         "type": "text",
        #         "text": {"body": notification.message_ar}
        #     }
        # )

        lang = _settings.APP_LANG
        message = notification.message_ar if lang == "ar" else notification.message_en
        logger.info(
            "[WhatsApp STUB] To: %s (%s)\nMessage: %s",
            notification.recipient_name,
            notification.recipient_contact,
            message,
        )
        _console.print(
            f"[green] WhatsApp[/green] → {notification.recipient_name} "
            f"({notification.recipient_contact})\n[dim]{message}[/dim]"
        )
        notification.sent = True
        return True

    def is_available(self) -> bool:
        return _settings.WHATSAPP_ENABLED and bool(_settings.WHATSAPP_API_TOKEN)


# ---------------------------------------------------------------------------
# Email adapter (stub)
# ---------------------------------------------------------------------------


class EmailNotificationAdapter(BaseNotificationAdapter):
    """Email notification adapter (stub)."""

    @property
    def channel(self) -> NotificationChannel:
        return NotificationChannel.EMAIL

    def send(self, notification: Notification) -> bool:
        if not _settings.EMAIL_ENABLED:
            return False

        lang = _settings.APP_LANG
        message = notification.message_ar if lang == "ar" else notification.message_en
        logger.info(
            "[Email STUB] To: %s (%s) | Subject: %s\nBody: %s",
            notification.recipient_name,
            notification.recipient_contact,
            notification.notification_type.label_en,
            message,
        )
        notification.sent = True
        return True

    def is_available(self) -> bool:
        return _settings.EMAIL_ENABLED and bool(_settings.SMTP_USERNAME)


# ---------------------------------------------------------------------------
# Notification Service
# ---------------------------------------------------------------------------


class NotificationService:
    """
    Central notification service.

    Dispatches notifications through the appropriate channel adapters,
    with automatic fallback to console.

    خدمة الإشعارات المركزية. ترسل الإشعارات عبر المحولات المناسبة
    مع الرجوع التلقائي إلى وحدة التحكم.
    """

    def __init__(self) -> None:
        self._adapters: dict[NotificationChannel, BaseNotificationAdapter] = {
            NotificationChannel.CONSOLE: ConsoleNotificationAdapter(),
            NotificationChannel.WHATSAPP: WhatsAppNotificationAdapter(),
            NotificationChannel.EMAIL: EmailNotificationAdapter(),
        }

    def register_adapter(self, adapter: BaseNotificationAdapter) -> None:
        """Register a custom notification adapter."""
        self._adapters[adapter.channel] = adapter

    def send(
        self,
        recipient_name: str,
        recipient_contact: str,
        notification_type: NotificationType,
        message_en: str,
        message_ar: str,
        preferred_channel: NotificationChannel = NotificationChannel.WHATSAPP,
        metadata: dict | None = None,
    ) -> bool:
        """
        Send a notification, falling back through channels as needed.

        Tries preferred_channel first, then WhatsApp, then console.

        Args:
            recipient_name: Display name of recipient.
            recipient_contact: Phone/email of recipient.
            notification_type: Type of notification.
            message_en: English message body.
            message_ar: Arabic message body.
            preferred_channel: Primary delivery channel.
            metadata: Extra context for the adapter.

        Returns:
            True if sent on any channel.
        """
        notification = Notification(
            recipient_name=recipient_name,
            recipient_contact=recipient_contact,
            notification_type=notification_type,
            message_en=message_en,
            message_ar=message_ar,
            channel=preferred_channel,
            metadata=metadata,
        )

        # Try channels in order: preferred → WhatsApp → console
        channel_order = [
            preferred_channel,
            NotificationChannel.WHATSAPP,
            NotificationChannel.EMAIL,
            NotificationChannel.CONSOLE,
        ]
        # Deduplicate while preserving order
        seen: set = set()
        ordered = []
        for c in channel_order:
            if c not in seen:
                seen.add(c)
                ordered.append(c)

        for channel in ordered:
            adapter = self._adapters.get(channel)
            if adapter and adapter.is_available() and adapter.send(notification):
                    logger.info(
                        "Notification sent via %s to %s [%s]",
                        channel.value, recipient_name, notification_type.value,
                    )
                    return True

        logger.warning("All notification channels failed for %s", recipient_name)
        return False

    # ------------------------------------------------------------------
    # Pre-built notification templates
    # ------------------------------------------------------------------

    def notify_rent_due(
        self, tenant_name: str, tenant_phone: str,
        amount: str, due_date: str, property_name: str,
    ) -> bool:
        """Send rent due reminder."""
        return self.send(
            recipient_name=tenant_name,
            recipient_contact=tenant_phone,
            notification_type=NotificationType.RENT_DUE,
            message_en=(
                f"Dear {tenant_name},\n\n"
                f"Your rent of {amount} for {property_name} is due on {due_date}.\n"
                "Please ensure timely payment to avoid late fees.\n\n"
                "QatariProp Property Management"
            ),
            message_ar=(
                f"عزيزي {tenant_name}،\n\n"
                f"نود تذكيركم بأن إيجار {property_name} البالغ {amount} "
                f"يستحق في {due_date}.\n"
                "يرجى السداد في الوقت المحدد لتجنب غرامة التأخير.\n\n"
                "نظام QatariProp لإدارة العقارات"
            ),
        )

    def notify_rent_overdue(
        self, tenant_name: str, tenant_phone: str,
        amount: str, days_overdue: int, property_name: str,
    ) -> bool:
        """Send overdue rent notice."""
        return self.send(
            recipient_name=tenant_name,
            recipient_contact=tenant_phone,
            notification_type=NotificationType.RENT_OVERDUE,
            message_en=(
                f"Dear {tenant_name},\n\n"
                f"Your rent of {amount} for {property_name} is {days_overdue} day(s) overdue.\n"
                "A late fee has been applied. Please contact us immediately.\n\n"
                "QatariProp Property Management"
            ),
            message_ar=(
                f"عزيزي {tenant_name}،\n\n"
                f"إيجار {property_name} البالغ {amount} متأخر منذ {days_overdue} يوم.\n"
                "تم تطبيق غرامة التأخير. يرجى التواصل معنا فوراً.\n\n"
                "نظام QatariProp لإدارة العقارات"
            ),
        )

    def notify_payment_received(
        self, tenant_name: str, tenant_phone: str,
        amount: str, reference: str, property_name: str,
    ) -> bool:
        """Send payment confirmation."""
        return self.send(
            recipient_name=tenant_name,
            recipient_contact=tenant_phone,
            notification_type=NotificationType.PAYMENT_RECEIVED,
            message_en=(
                f"Dear {tenant_name},\n\n"
                f"We have received your payment of {amount} for {property_name}.\n"
                f"Reference: {reference}\n\n"
                "Thank you!\nQatariProp Property Management"
            ),
            message_ar=(
                f"عزيزي {tenant_name}،\n\n"
                f"تم استلام دفعتكم البالغة {amount} لعقار {property_name}.\n"
                f"المرجع: {reference}\n\n"
                "شكراً لكم!\nنظام QatariProp لإدارة العقارات"  # noqa: RUF001
            ),
        )

    def notify_contract_expiring(
        self, tenant_name: str, tenant_phone: str,
        days_remaining: int, end_date: str, property_name: str,
    ) -> bool:
        """Send contract expiry reminder."""
        return self.send(
            recipient_name=tenant_name,
            recipient_contact=tenant_phone,
            notification_type=NotificationType.CONTRACT_EXPIRING,
            message_en=(
                f"Dear {tenant_name},\n\n"
                f"Your lease for {property_name} expires in {days_remaining} day(s) on {end_date}.\n"
                "Please contact us to discuss renewal options.\n\n"
                "QatariProp Property Management"
            ),
            message_ar=(
                f"عزيزي {tenant_name}،\n\n"
                f"عقد إيجار {property_name} ينتهي خلال {days_remaining} يوم بتاريخ {end_date}.\n"
                "يرجى التواصل معنا لمناقشة خيارات التجديد.\n\n"
                "نظام QatariProp لإدارة العقارات"
            ),
        )

    def notify_maintenance_update(
        self, tenant_name: str, tenant_phone: str,
        request_ref: str, new_status: str, property_name: str,
    ) -> bool:
        """Send maintenance status update."""
        return self.send(
            recipient_name=tenant_name,
            recipient_contact=tenant_phone,
            notification_type=NotificationType.MAINTENANCE_UPDATE,
            message_en=(
                f"Dear {tenant_name},\n\n"
                f"Your maintenance request {request_ref} for {property_name} "
                f"has been updated to: {new_status}\n\n"
                "QatariProp Property Management"
            ),
            message_ar=(
                f"عزيزي {tenant_name}،\n\n"
                f"تم تحديث طلب الصيانة {request_ref} لعقار {property_name} "
                f"إلى: {new_status}\n\n"
                "نظام QatariProp لإدارة العقارات"
            ),
        )
