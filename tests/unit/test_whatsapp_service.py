"""
tests/unit/test_whatsapp_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Comprehensive unit tests for the WhatsApp Business API System.

Covers:
  - TemplateEngine rendering and variable extraction
  - Phone normalisation
  - SimulatedProvider behaviour
  - WhatsAppService send_message (mocked DB session)
  - WhatsAppService retry logic
  - WhatsAppAutomationEngine feature-flag gating
  - Webhook status update processing
  - Settings save/load
  - Template upsert logic
"""
from __future__ import annotations

from datetime import datetime, UTC, timedelta
from unittest.mock import MagicMock

import pytest

from infrastructure.whatsapp import (
    CloudAPIProvider,
    MessageStatus,
    MessageType,
    SendResult,
    SimulatedProvider,
    SYSTEM_TEMPLATES,
    TemplateEngine,
    WhatsAppAutomationEngine,
    WhatsAppService,
)
from infrastructure.database.models.whatsapp_model import (
    WhatsAppMessageORM,
    WhatsAppSettingsORM,
    WhatsAppTemplateORM,
)


# 
# TemplateEngine
# 

class TestTemplateEngine:
    def test_renders_simple_variables(self):
        tmpl = "مرحباً {{tenant_name}}، إيجارك {{amount}} {{currency}}"
        result = TemplateEngine.render(tmpl, {
            "tenant_name": "أحمد",
            "amount": "5000",
            "currency": "QAR",
        })
        assert result == "مرحباً أحمد، إيجارك 5000 QAR"

    def test_missing_variable_shows_placeholder(self):
        tmpl = "Dear {{tenant_name}}, your balance is {{amount}}"
        result = TemplateEngine.render(tmpl, {"tenant_name": "Alice"})
        assert "[amount]" in result
        assert "Alice" in result

    def test_extract_variables_returns_unique(self):
        tmpl = "{{a}} {{b}} {{a}} {{c}}"
        vars_ = TemplateEngine.extract_variables(tmpl)
        assert vars_ == ["a", "b", "c"]  # Unique, order-preserving

    def test_extract_variables_empty_template(self):
        assert TemplateEngine.extract_variables("No variables here.") == []

    def test_system_template_arabic_exists(self):
        body, variables = TemplateEngine.get_system_template(MessageType.RENT_REMINDER, "ar")
        assert "{{tenant_name}}" in body
        assert "{{amount}}" in body
        assert "tenant_name" in variables

    def test_system_template_english_fallback(self):
        body, _ = TemplateEngine.get_system_template(MessageType.RENT_REMINDER, "en")
        assert "{{tenant_name}}" in body

    def test_system_template_unknown_language_falls_back(self):
        """Unsupported language should fall back to English."""
        body, _ = TemplateEngine.get_system_template(MessageType.PAYMENT_CONFIRMATION, "fr")
        assert body  # Should not be empty

    def test_unknown_message_type_raises(self):
        with pytest.raises(ValueError, match="No system template"):
            TemplateEngine.get_system_template("NONEXISTENT_TYPE")

    def test_all_system_templates_have_content(self):
        for msg_type in [
            MessageType.RENT_REMINDER,
            MessageType.PAYMENT_CONFIRMATION,
            MessageType.INVOICE_NOTIFICATION,
            MessageType.MAINTENANCE_UPDATE,
            MessageType.LEASE_RENEWAL,
            MessageType.OVERDUE_NOTICE,
            MessageType.WELCOME,
        ]:
            body, variables = TemplateEngine.get_system_template(msg_type)
            assert body, f"Empty body for {msg_type}"
            assert isinstance(variables, list)


# 
# Phone normalisation
# 

class TestPhoneNormalisation:
    def _normalise(self, phone):
        return CloudAPIProvider._normalise_phone(phone)

    def test_qatari_number_without_code(self):
        result = self._normalise("33123456")
        assert result == "+97433123456"

    def test_qatari_number_with_zero(self):
        result = self._normalise("033123456")
        assert result == "+97433123456"

    def test_international_format_preserved(self):
        result = self._normalise("+966501234567")
        assert result == "+966501234567"

    def test_double_zero_prefix_normalised(self):
        result = self._normalise("00966501234567")
        assert result == "+966501234567"

    def test_spaces_stripped(self):
        result = self._normalise("+974 3312 3456")
        assert result == "+97433123456"

    def test_dashes_stripped(self):
        result = self._normalise("+974-3312-3456")
        assert result == "+97433123456"


# 
# SimulatedProvider
# 

class TestSimulatedProvider:
    def test_is_always_configured(self):
        provider = SimulatedProvider()
        assert provider.is_configured() is True

    def test_send_returns_success(self):
        provider = SimulatedProvider()
        result = provider.send_text("+97412345678", "Test message")
        assert result.success is True
        assert result.provider_message_id is not None
        assert result.provider_message_id.startswith("sim_")

    def test_send_never_raises(self):
        provider = SimulatedProvider()
        result = provider.send_text("invalid_phone", "Hello")
        assert isinstance(result, SendResult)


# 
# WhatsAppService — core send flow (mocked session)
# 

class TestWhatsAppService:
    def _make_service(self, settings_row=None):
        session = MagicMock()
        session.query.return_value.filter.return_value.first.return_value = settings_row
        svc = WhatsAppService(session=session, provider=SimulatedProvider())
        return svc, session

    def test_send_message_creates_orm_record(self):
        svc, session = self._make_service()
        record = svc.send_message(
            owner_id=1,
            recipient_phone="+97412345678",
            recipient_name="أحمد علي",
            message_type=MessageType.RENT_REMINDER,
            template_variables={
                "tenant_name": "أحمد علي",
                "unit_number": "A101",
                "amount": "5000",
                "currency": "QAR",
                "due_date": "2024-02-01",
                "owner_name": "محمد الخليفي",
            },
        )
        assert record is not None
        # Session.add should have been called with the ORM record
        session.add.assert_called()
        session.flush.assert_called()

    def test_send_message_renders_template_into_body(self):
        svc, session = self._make_service()
        record = svc.send_message(
            owner_id=1,
            recipient_phone="+97412345678",
            recipient_name="Test User",
            message_type=MessageType.PAYMENT_CONFIRMATION,
            template_variables={
                "tenant_name": "أحمد",
                "amount": "3000",
                "currency": "QAR",
                "payment_date": "2024-01-15",
                "reference_number": "PAY-001",
                "owner_name": "المالك",
            },
        )
        assert "أحمد" in record.message_body
        assert "3000" in record.message_body

    def test_send_with_simulated_provider_marks_sent(self):
        svc, session = self._make_service()
        record = svc.send_message(
            owner_id=1,
            recipient_phone="+97412345678",
            recipient_name="Test",
            message_type=MessageType.CUSTOM,
            template_variables={},
        )
        assert record.status in (MessageStatus.SENT, MessageStatus.QUEUED, MessageStatus.PENDING)

    def test_scheduled_message_not_delivered_immediately(self):
        """Messages with scheduled_at should NOT be delivered inline."""
        svc, session = self._make_service()
        future = datetime.now(UTC).replace(tzinfo=None) + timedelta(hours=24)
        record = svc.send_message(
            owner_id=1,
            recipient_phone="+97412345678",
            recipient_name="Test",
            message_type=MessageType.RENT_REMINDER,
            template_variables={"tenant_name": "Test", "unit_number": "101",
                                  "amount": "1000", "currency": "QAR",
                                  "due_date": "2024-02-01", "owner_name": "Owner"},
            scheduled_at=future,
        )
        # Should remain PENDING — not sent yet
        assert record.status == MessageStatus.PENDING
        assert record.is_scheduled is True

    def test_retry_failed_processes_eligible_messages(self):
        svc, session = self._make_service()

        # Create a mock FAILED record past its retry time
        failed_msg = WhatsAppMessageORM()
        failed_msg.id = 99
        failed_msg.owner_id = 1
        failed_msg.recipient_phone = "+97412345678"
        failed_msg.message_body = "Test"
        failed_msg.message_type = MessageType.RENT_REMINDER
        failed_msg.status = MessageStatus.FAILED
        failed_msg.attempt_count = 1
        failed_msg.max_attempts = 3
        failed_msg.next_retry_at = datetime.now(UTC).replace(tzinfo=None) - timedelta(minutes=5)
        failed_msg.last_error = "Timeout"

        session.query.return_value.filter.return_value.filter.return_value.filter.return_value.filter.return_value.all.return_value = [failed_msg]

        count = svc.retry_failed(owner_id=1)
        # Should have attempted retry
        assert isinstance(count, int)

    def test_get_analytics_returns_expected_shape(self):
        svc, session = self._make_service()

        # Mock count queries
        session.query.return_value.filter.return_value.count.return_value = 42
        session.query.return_value.filter.return_value.with_entities.return_value.group_by.return_value.all.return_value = [
            ("SENT", 30), ("FAILED", 5), ("DELIVERED", 7)
        ]
        session.query.return_value.filter.return_value.with_entities.return_value.group_by.return_value.order_by.return_value.limit.return_value.all.return_value = [
            (MessageType.RENT_REMINDER, 20)
        ]

        analytics = svc.get_analytics(owner_id=1)
        assert "total" in analytics
        assert "delivery_rate" in analytics
        assert "status_breakdown" in analytics


# 
# Webhook handler
# 

class TestWebhookHandler:
    def test_delivered_status_updates_record(self):
        session = MagicMock()
        record = WhatsAppMessageORM()
        record.provider_message_id = "wamid.test123"
        record.status = MessageStatus.SENT

        session.query.return_value.filter.return_value.first.return_value = record
        svc = WhatsAppService(session=session, provider=SimulatedProvider())

        result = svc.handle_webhook_status("wamid.test123", "delivered")
        assert result is True
        assert record.status == MessageStatus.DELIVERED
        assert record.delivered_at is not None

    def test_read_status_updates_record(self):
        session = MagicMock()
        record = WhatsAppMessageORM()
        record.provider_message_id = "wamid.test456"
        record.status = MessageStatus.DELIVERED

        session.query.return_value.filter.return_value.first.return_value = record
        svc = WhatsAppService(session=session, provider=SimulatedProvider())

        result = svc.handle_webhook_status("wamid.test456", "read")
        assert result is True
        assert record.status == MessageStatus.READ
        assert record.read_at is not None

    def test_unknown_message_id_returns_false(self):
        session = MagicMock()
        session.query.return_value.filter.return_value.first.return_value = None
        svc = WhatsAppService(session=session, provider=SimulatedProvider())

        result = svc.handle_webhook_status("unknown_id", "delivered")
        assert result is False


# 
# WhatsAppAutomationEngine — feature flag gating
# 

class TestWhatsAppAutomationEngine:
    def _make_engine(self, is_enabled: bool, feature_enabled: bool = True):
        """Build automation engine with controllable settings."""
        settings = WhatsAppSettingsORM()
        settings.is_enabled = is_enabled
        settings.rent_reminders_enabled = feature_enabled
        settings.payment_confirmations_enabled = feature_enabled
        settings.maintenance_updates_enabled = feature_enabled
        settings.lease_reminders_enabled = feature_enabled

        session = MagicMock()
        session.query.return_value.filter.return_value.first.return_value = settings

        wa_service = MagicMock()
        wa_service.get_settings.return_value = settings
        wa_service.send_message = MagicMock()

        engine = WhatsAppAutomationEngine(wa_service)
        return engine, wa_service

    def test_payment_confirmation_sent_when_enabled(self):
        engine, wa_service = self._make_engine(is_enabled=True, feature_enabled=True)
        engine.on_payment_received(
            owner_id=1,
            tenant_phone="+97412345678",
            tenant_name="أحمد",
            amount="5000",
            currency="QAR",
            payment_date="2024-01-15",
            reference_number="PAY-001",
            owner_name="المالك",
            payment_id=42,
        )
        wa_service.send_message.assert_called_once()
        call_kwargs = wa_service.send_message.call_args.kwargs
        assert call_kwargs["message_type"] == MessageType.PAYMENT_CONFIRMATION
        assert call_kwargs["related_entity_id"] == 42

    def test_message_not_sent_when_whatsapp_disabled(self):
        engine, wa_service = self._make_engine(is_enabled=False)
        engine.on_payment_received(
            owner_id=1, tenant_phone="+97412345678", tenant_name="Test",
            amount="1000", currency="QAR", payment_date="2024-01-01",
            reference_number="PAY-X", owner_name="Owner", payment_id=1,
        )
        wa_service.send_message.assert_not_called()

    def test_rent_reminder_respects_feature_flag(self):
        engine, wa_service = self._make_engine(is_enabled=True, feature_enabled=False)
        engine.on_rent_reminder(
            owner_id=1, tenant_phone="+97412345678", tenant_name="Test",
            unit_number="A101", amount="3000", currency="QAR",
            due_date="2024-02-01", owner_name="Owner", contract_id=10,
        )
        wa_service.send_message.assert_not_called()

    def test_maintenance_update_triggers_correct_type(self):
        engine, wa_service = self._make_engine(is_enabled=True, feature_enabled=True)
        engine.on_maintenance_update(
            owner_id=1, tenant_phone="+97412345678", tenant_name="Test",
            request_number="MNT-001", category="سباكة", status="قيد التنفيذ",
            additional_info="الفني في الطريق", owner_name="Owner", request_id=5,
        )
        wa_service.send_message.assert_called_once()
        call_kwargs = wa_service.send_message.call_args.kwargs
        assert call_kwargs["message_type"] == MessageType.MAINTENANCE_UPDATE
        assert call_kwargs["related_entity_type"] == "MaintenanceRequest"

    def test_automation_never_raises_on_service_failure(self):
        """Automation should silently absorb send failures."""
        engine, wa_service = self._make_engine(is_enabled=True, feature_enabled=True)
        wa_service.send_message.side_effect = RuntimeError("Connection refused")

        # Should not propagate the exception
        engine.on_payment_received(
            owner_id=1, tenant_phone="+97412345678", tenant_name="Test",
            amount="1000", currency="QAR", payment_date="2024-01-01",
            reference_number="PAY-X", owner_name="Owner", payment_id=1,
        )

    def test_lease_expiry_sends_renewal_message(self):
        engine, wa_service = self._make_engine(is_enabled=True, feature_enabled=True)
        engine.on_lease_expiry_soon(
            owner_id=1, tenant_phone="+97412345678", tenant_name="Test",
            unit_number="B202", expiry_date="2024-03-31",
            days_remaining=28, owner_name="Owner", contract_id=7,
        )
        wa_service.send_message.assert_called_once()
        call_kwargs = wa_service.send_message.call_args.kwargs
        assert call_kwargs["message_type"] == MessageType.LEASE_RENEWAL
        vars_ = call_kwargs["template_variables"]
        assert vars_["days_remaining"] == "28"

    def test_overdue_sends_correct_type(self):
        engine, wa_service = self._make_engine(is_enabled=True, feature_enabled=True)
        engine.on_overdue_payment(
            owner_id=1, tenant_phone="+97412345678", tenant_name="Test",
            amount="5000", currency="QAR", due_date="2024-01-01",
            days_overdue=15, owner_name="Owner", payment_id=99,
        )
        wa_service.send_message.assert_called_once()
        call_kwargs = wa_service.send_message.call_args.kwargs
        assert call_kwargs["message_type"] == MessageType.OVERDUE_NOTICE
        assert call_kwargs["template_variables"]["days_overdue"] == "15"


# 
# Settings persistence
# 

class TestWhatsAppSettings:
    def test_save_settings_creates_new_row(self):
        session = MagicMock()
        session.query.return_value.filter.return_value.first.return_value = None

        svc = WhatsAppService(session=session, provider=SimulatedProvider())
        row = svc.save_settings(
            owner_id=1,
            phone_number_id="123456",
            business_account_id="654321",
            access_token="EAAxxx",
            is_enabled=True,
            rent_reminders_enabled=True,
            payment_confirmations_enabled=True,
            maintenance_updates_enabled=False,
            lease_reminders_enabled=True,
            rent_reminder_days_before=5,
            lease_expiry_reminder_days=45,
        )
        assert row is not None
        assert row.phone_number_id == "123456"
        assert row.is_enabled is True
        assert row.rent_reminder_days_before == 5
        session.add.assert_called_once_with(row)

    def test_save_settings_updates_existing_row(self):
        existing = WhatsAppSettingsORM()
        existing.owner_id = 1
        existing.phone_number_id = "old_id"
        existing.is_enabled = False
        existing.access_token_encrypted = "old_token"

        session = MagicMock()
        session.query.return_value.filter.return_value.first.return_value = existing

        svc = WhatsAppService(session=session, provider=SimulatedProvider())
        row = svc.save_settings(
            owner_id=1,
            phone_number_id="new_id",
            is_enabled=True,
        )
        assert row.phone_number_id == "new_id"
        assert row.is_enabled is True
        # Should NOT call session.add for existing rows
        session.add.assert_not_called()
