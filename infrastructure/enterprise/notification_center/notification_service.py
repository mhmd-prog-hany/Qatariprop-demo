"""
infrastructure/enterprise/notification_center/notification_service.py
=======================================================================
Unified Notification Center — all channels, templates, preferences.
Additive — does not touch existing WhatsApp notification infrastructure.
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Optional

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class NotificationService:
    """
    Central notification dispatcher.
    Persists every notification to notification_messages,
    respects user preferences, and routes to the correct channel adapters.
    """

    def __init__(self, session: Session) -> None:
        self._session = session

    # ------------------------------------------------------------------
    # Core send
    # ------------------------------------------------------------------

    def send(
        self,
        *,
        owner_user_id: int,
        notification_type: str,
        title: str,
        body: str,
        channel: str = "in_app",
        recipient_user_id: Optional[int] = None,
        recipient_email: str = "",
        recipient_phone: str = "",
        title_ar: str = "",
        body_ar: str = "",
        action_url: str = "",
        action_label: str = "",
        icon: str = "bell",
        priority: str = "normal",
        entity_type: str = "",
        entity_id: Optional[int] = None,
        data: Optional[dict] = None,
        template_key: Optional[str] = None,
    ) -> int:
        """
        Persist and dispatch a notification.
        Returns the notification message id.
        """
        import json
        from infrastructure.database.models.enterprise_models import NotificationMessageORM

        # Check user preferences
        if recipient_user_id and not self._channel_allowed(recipient_user_id, notification_type, channel):
            logger.debug(
                "Notification suppressed by user preference: user=%s type=%s channel=%s",
                recipient_user_id, notification_type, channel,
            )
            return -1

        msg = NotificationMessageORM(
            owner_user_id=owner_user_id,
            recipient_user_id=recipient_user_id,
            recipient_email=recipient_email,
            recipient_phone=recipient_phone,
            notification_type=notification_type,
            channel=channel,
            title=title,
            title_ar=title_ar,
            body=body,
            body_ar=body_ar,
            action_url=action_url,
            action_label=action_label,
            icon=icon,
            priority=priority,
            entity_type=entity_type,
            entity_id=entity_id,
            data_json=json.dumps(data or {}),
            status="pending",
        )
        self._session.add(msg)
        self._session.flush()

        # Dispatch
        success = self._dispatch(msg)
        msg.status = "sent" if success else "failed"
        if success:
            msg.sent_at = datetime.now(UTC).replace(tzinfo=None)
        else:
            msg.failed_at = datetime.now(UTC).replace(tzinfo=None)

        self._session.flush()

        # Real-time push: if the recipient has a live WS/SSE connection,
        # deliver instantly instead of waiting for the next poll.
        if recipient_user_id and success:
            try:
                from infrastructure.notifications.ws_manager import ws_manager
                ws_manager.push(recipient_user_id, self._serialize_msg(msg))
            except Exception:
                logger.debug("WS push skipped for message %s", msg.id, exc_info=True)

            # Mobile push via Expo Push API
            try:
                import asyncio
                from presentation.web.routers.api_v1.push_tokens_api import (
                    get_push_tokens_for_user, send_expo_push,
                )
                tokens = get_push_tokens_for_user(recipient_user_id)
                if tokens:
                    loop = asyncio.get_event_loop()
                    if loop.is_running():
                        loop.create_task(send_expo_push(tokens, title, body))
                    else:
                        loop.run_until_complete(send_expo_push(tokens, title, body))
            except Exception:
                logger.debug("Expo push skipped for message %s", msg.id, exc_info=True)

        return msg.id

    def send_bulk(
        self,
        *,
        owner_user_id: int,
        recipient_user_ids: list[int],
        notification_type: str,
        title: str,
        body: str,
        channel: str = "in_app",
        **kwargs,
    ) -> list[int]:
        """Send the same notification to multiple recipients."""
        ids = []
        for uid in recipient_user_ids:
            nid = self.send(
                owner_user_id=owner_user_id,
                recipient_user_id=uid,
                notification_type=notification_type,
                title=title,
                body=body,
                channel=channel,
                **kwargs,
            )
            ids.append(nid)
        return ids

    # ------------------------------------------------------------------
    # Smart notifications (domain-aware)
    # ------------------------------------------------------------------

    def notify_lease_expiring(
        self,
        owner_user_id: int,
        contract_id: int,
        tenant_name: str,
        property_name: str,
        days_remaining: int,
    ) -> int:
        return self.send(
            owner_user_id=owner_user_id,
            notification_type="contract_expiring",
            title=f"Lease Expiring in {days_remaining} Days",
            title_ar=f"العقد ينتهي خلال {days_remaining} أيام",
            body=f"Lease for {tenant_name} at {property_name} expires in {days_remaining} days.",
            body_ar=f"عقد {tenant_name} في {property_name} ينتهي خلال {days_remaining} أيام.",
            channel="in_app",
            icon="calendar",
            priority="high" if days_remaining <= 7 else "normal",
            entity_type="contract",
            entity_id=contract_id,
            action_url=f"/contracts/{contract_id}",
            action_label="View Contract",
        )

    def notify_payment_overdue(
        self,
        owner_user_id: int,
        payment_id: int,
        tenant_name: str,
        amount: float,
        currency: str = "QAR",
        days_overdue: int = 0,
    ) -> int:
        return self.send(
            owner_user_id=owner_user_id,
            notification_type="rent_overdue",
            title="Payment Overdue",
            title_ar="دفعة متأخرة",
            body=f"Payment of {amount:,.2f} {currency} from {tenant_name} is {days_overdue} days overdue.",
            body_ar=f"دفعة {amount:,.2f} {currency} من {tenant_name} متأخرة {days_overdue} أيام.",
            channel="in_app",
            icon="alert-circle",
            priority="urgent",
            entity_type="payment",
            entity_id=payment_id,
            action_url=f"/payments/{payment_id}",
        )

    def notify_maintenance_update(
        self,
        owner_user_id: int,
        maintenance_id: int,
        status: str,
        property_name: str,
    ) -> int:
        return self.send(
            owner_user_id=owner_user_id,
            notification_type="maintenance_update",
            title=f"Maintenance Request {status.replace('_', ' ').title()}",
            title_ar=f"طلب صيانة: {status}",
            body=f"Maintenance request at {property_name} is now {status.replace('_', ' ')}.",
            body_ar=f"طلب الصيانة في {property_name} أصبح {status}.",
            channel="in_app",
            icon="tool",
            entity_type="maintenance",
            entity_id=maintenance_id,
            action_url=f"/maintenance/{maintenance_id}",
        )

    def notify_workflow_approval_needed(
        self,
        owner_user_id: int,
        instance_id: int,
        task_id: int,
        approver_user_id: int,
        workflow_title: str,
    ) -> int:
        return self.send(
            owner_user_id=owner_user_id,
            recipient_user_id=approver_user_id,
            notification_type="approval_request",
            title=f"Approval Required: {workflow_title}",
            title_ar=f"يتطلب موافقة: {workflow_title}",
            body=f"Your approval is required for: {workflow_title}",
            body_ar=f"مطلوب موافقتك على: {workflow_title}",
            channel="in_app",
            icon="check-circle",
            priority="high",
            entity_type="workflow_instance",
            entity_id=instance_id,
            action_url=f"/workflows/tasks/{task_id}",
            action_label="Review & Decide",
        )

    # ------------------------------------------------------------------
    # Inbox operations
    # ------------------------------------------------------------------

    def get_inbox(
        self,
        user_id: int,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> dict:
        from infrastructure.database.models.enterprise_models import NotificationMessageORM
        q = (
            self._session.query(NotificationMessageORM)
            .filter(NotificationMessageORM.recipient_user_id == user_id)
            .filter(NotificationMessageORM.channel == "in_app")
        )
        if unread_only:
            q = q.filter(NotificationMessageORM.is_read.is_(False))
        total = q.count()
        messages = (
            q.order_by(NotificationMessageORM.created_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )
        unread_count = (
            self._session.query(NotificationMessageORM)
            .filter(
                NotificationMessageORM.recipient_user_id == user_id,
                NotificationMessageORM.channel == "in_app",
                NotificationMessageORM.is_read.is_(False),
            )
            .count()
        )
        return {
            "total": total,
            "unread_count": unread_count,
            "messages": [self._serialize_msg(m) for m in messages],
        }

    def mark_read(self, user_id: int, message_id: int) -> bool:
        from infrastructure.database.models.enterprise_models import NotificationMessageORM
        msg = (
            self._session.query(NotificationMessageORM)
            .filter_by(id=message_id, recipient_user_id=user_id)
            .first()
        )
        if msg is None:
            return False
        msg.mark_read()
        self._session.flush()
        return True

    def mark_all_read(self, user_id: int) -> int:
        from infrastructure.database.models.enterprise_models import NotificationMessageORM
        now = datetime.now(UTC).replace(tzinfo=None)
        updated = (
            self._session.query(NotificationMessageORM)
            .filter(
                NotificationMessageORM.recipient_user_id == user_id,
                NotificationMessageORM.is_read.is_(False),
                NotificationMessageORM.channel == "in_app",
            )
            .update({"is_read": True, "read_at": now, "status": "read"})
        )
        self._session.flush()
        return updated

    # ------------------------------------------------------------------
    # Preferences
    # ------------------------------------------------------------------

    def get_preferences(self, user_id: int) -> list[dict]:
        from infrastructure.database.models.enterprise_models import NotificationPreferenceORM
        prefs = (
            self._session.query(NotificationPreferenceORM)
            .filter_by(user_id=user_id)
            .all()
        )
        return [
            {
                "notification_type": p.notification_type,
                "in_app": p.channel_in_app,
                "email": p.channel_email,
                "sms": p.channel_sms,
                "push": p.channel_push,
                "whatsapp": p.channel_whatsapp,
                "frequency": p.frequency,
            }
            for p in prefs
        ]

    def update_preference(
        self,
        user_id: int,
        notification_type: str,
        channels: dict,
        frequency: str = "immediate",
    ) -> None:
        from infrastructure.database.models.enterprise_models import NotificationPreferenceORM
        pref = (
            self._session.query(NotificationPreferenceORM)
            .filter_by(user_id=user_id, notification_type=notification_type)
            .first()
        )
        if pref is None:
            pref = NotificationPreferenceORM(user_id=user_id, notification_type=notification_type)
            self._session.add(pref)
        pref.channel_in_app = channels.get("in_app", True)
        pref.channel_email = channels.get("email", True)
        pref.channel_sms = channels.get("sms", False)
        pref.channel_push = channels.get("push", True)
        pref.channel_whatsapp = channels.get("whatsapp", False)
        pref.frequency = frequency
        self._session.flush()

    # ------------------------------------------------------------------
    # Broadcast / Policy
    # ------------------------------------------------------------------

    def broadcast(
        self,
        *,
        owner_user_id: int,
        title: str,
        body: str,
        target_user_ids: list[int],
        channels: Optional[list[str]] = None,
        title_ar: str = "",
        body_ar: str = "",
    ) -> dict:
        """Broadcast a message to multiple users via multiple channels."""
        channels = channels or ["in_app"]
        sent = 0
        for uid in target_user_ids:
            for channel in channels:
                self.send(
                    owner_user_id=owner_user_id,
                    recipient_user_id=uid,
                    notification_type="general",
                    channel=channel,
                    title=title,
                    title_ar=title_ar,
                    body=body,
                    body_ar=body_ar,
                )
                sent += 1
        return {"sent": sent, "recipients": len(target_user_ids), "channels": channels}

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _channel_allowed(self, user_id: int, notification_type: str, channel: str) -> bool:
        from infrastructure.database.models.enterprise_models import NotificationPreferenceORM
        pref = (
            self._session.query(NotificationPreferenceORM)
            .filter_by(user_id=user_id, notification_type=notification_type)
            .first()
        )
        if pref is None:
            return True  # default: all channels allowed
        return pref.channel_enabled(channel)

    def _dispatch(self, msg) -> bool:
        """Route to the correct channel adapter. Returns True on success."""
        channel = msg.channel
        if channel == "in_app":
            return True  # persisted = delivered for in-app
        elif channel == "email":
            return self._dispatch_email(msg)
        elif channel in ("sms", "push", "whatsapp"):
            # Architecture-ready stubs — implement adapters per channel
            logger.info("Channel %s queued for external dispatch (msg_id=%s)", channel, msg.id)
            return True
        return True

    def _dispatch_email(self, msg) -> bool:
        """Attempt email delivery via SMTP (best-effort)."""
        try:
            from infrastructure.config.settings import get_settings
            settings = get_settings()
            if not settings.EMAIL_ENABLED or not msg.recipient_email:
                return True
            import smtplib
            from email.mime.multipart import MIMEMultipart
            from email.mime.text import MIMEText
            m = MIMEMultipart("alternative")
            m["Subject"] = msg.title
            m["From"] = settings.EMAIL_FROM
            m["To"] = msg.recipient_email
            m.attach(MIMEText(msg.body, "plain", "utf-8"))
            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
                if settings.SMTP_USE_TLS:
                    smtp.starttls()
                if settings.SMTP_USERNAME:
                    smtp.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
                smtp.sendmail(settings.EMAIL_FROM, [msg.recipient_email], m.as_string())
            return True
        except Exception as exc:
            logger.warning("Email dispatch failed for msg_id=%s: %s", msg.id, exc)
            msg.error_message = str(exc)
            return False

    def _serialize_msg(self, msg) -> dict:
        return {
            "id": msg.id,
            "notification_type": msg.notification_type,
            "channel": msg.channel,
            "title": msg.title,
            "title_ar": msg.title_ar,
            "body": msg.body,
            "body_ar": msg.body_ar,
            "action_url": msg.action_url,
            "action_label": msg.action_label,
            "icon": msg.icon,
            "priority": msg.priority,
            "is_read": msg.is_read,
            "read_at": msg.read_at.isoformat() if msg.read_at else None,
            "status": msg.status,
            "entity_type": msg.entity_type,
            "entity_id": msg.entity_id,
            "created_at": msg.created_at.isoformat() if msg.created_at else None,
        }
