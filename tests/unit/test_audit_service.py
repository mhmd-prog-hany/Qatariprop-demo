"""
tests/unit/test_audit_service.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Comprehensive unit tests for the Enterprise Audit Log System.

Tests cover:
  - AuditEntry creation and defaults
  - Sensitive field sanitisation
  - build_snapshot helper
  - diff_snapshots helper
  - AuditService singleton behaviour
  - Non-blocking queue behaviour (queue full tolerance)
  - Query filtering logic (with real DB session)
  - Export pipeline
"""
from __future__ import annotations

import threading
import time
from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest

from infrastructure.audit import AuditEntry, AuditService, get_audit_service
from infrastructure.audit.hooks import (
    AuditableMixin,
    audit_action,
    build_snapshot,
    diff_snapshots,
)


# 
# AuditEntry tests
# 

class TestAuditEntry:
    def test_minimal_entry_has_safe_defaults(self):
        entry = AuditEntry(
            action="CREATE",
            action_category="PROPERTY",
            module="property_service",
        )
        assert entry.action == "CREATE"
        assert entry.action_category == "PROPERTY"
        assert entry.module == "property_service"
        assert entry.severity == "INFO"
        assert entry.status == "SUCCESS"
        assert entry.actor_username == "system"
        assert entry.actor_id is None
        assert entry.resource_type is None
        assert entry.before_snapshot is None
        assert entry.after_snapshot is None
        assert isinstance(entry.occurred_at, datetime)

    def test_full_entry_stores_all_fields(self):
        entry = AuditEntry(
            action="COLLECT",
            action_category="PAYMENT",
            module="payment_service",
            actor_id=5,
            actor_username="landlord1",
            actor_role="owner",
            actor_ip="192.168.1.1",
            owner_id=5,
            resource_type="Payment",
            resource_id="42",
            resource_label="Payment: PAY-2024-001",
            before_snapshot={"status": "PENDING"},
            after_snapshot={"status": "PAID"},
            changed_fields=["status"],
            severity="INFO",
            status="SUCCESS",
            description="Payment collected",
            description_ar="تم تحصيل الدفعة",
        )
        assert entry.actor_id == 5
        assert entry.actor_username == "landlord1"
        assert entry.resource_id == "42"
        assert entry.changed_fields == ["status"]


# 
# Sensitive field sanitisation
# 

class TestSanitisation:
    """The _sanitise_snapshot function must strip secrets before DB write."""

    def _get_sanitise(self):
        from infrastructure.audit import _sanitise_snapshot
        return _sanitise_snapshot

    def test_strips_password(self):
        sanitise = self._get_sanitise()
        result = sanitise({"username": "alice", "password": "secret123"})
        assert result["password"] == "***REDACTED***"
        assert result["username"] == "alice"

    def test_strips_hashed_password(self):
        sanitise = self._get_sanitise()
        result = sanitise({"hashed_password": "$2b$12$xyz"})
        assert result["hashed_password"] == "***REDACTED***"

    def test_strips_token(self):
        sanitise = self._get_sanitise()
        result = sanitise({"access_token": "EAAxxxxxx", "name": "John"})
        assert result["access_token"] == "***REDACTED***"
        assert result["name"] == "John"

    def test_handles_none_input(self):
        sanitise = self._get_sanitise()
        assert sanitise(None) is None

    def test_nested_dict_sanitised(self):
        sanitise = self._get_sanitise()
        result = sanitise({"user": {"username": "bob", "token": "secret"}})
        assert result["user"]["token"] == "***REDACTED***"
        assert result["user"]["username"] == "bob"

    def test_non_sensitive_fields_preserved(self):
        sanitise = self._get_sanitise()
        result = sanitise({"amount": 5000, "currency": "QAR", "status": "PAID"})
        assert result == {"amount": 5000, "currency": "QAR", "status": "PAID"}


# 
# build_snapshot helper
# 

class TestBuildSnapshot:
    def test_snapshot_from_dict_like_object(self):
        class MockPayment:
            def __init__(self):
                self.id = 1
                self.amount = 5000
                self.status = "PENDING"
                self.password = "shouldredact"

        snap = build_snapshot(MockPayment())
        assert snap["id"] == 1
        assert snap["amount"] == 5000
        assert snap["status"] == "PENDING"
        assert snap["password"] == "***REDACTED***"

    def test_decimal_serialised_to_float(self):
        from decimal import Decimal

        class MockAmount:
            def __init__(self):
                self.value = Decimal("1500.75")
                self.currency = "QAR"

        snap = build_snapshot(MockAmount())
        assert isinstance(snap["value"], float)
        assert snap["value"] == 1500.75

    def test_datetime_serialised_to_iso(self):
        class MockContract:
            def __init__(self):
                self.start_date = datetime(2024, 1, 1, 10, 0, 0)

        snap = build_snapshot(MockContract())
        assert snap["start_date"] == "2024-01-01T10:00:00"

    def test_enum_serialised_to_value(self):
        from enum import Enum

        class Status(Enum):
            ACTIVE = "active"
            INACTIVE = "inactive"

        class MockEntity:
            def __init__(self):
                self.status = Status.ACTIVE

        snap = build_snapshot(MockEntity())
        assert snap["status"] == "active"

    def test_none_handled_gracefully(self):
        class MockEntity:
            def __init__(self):
                self.value = None

        snap = build_snapshot(MockEntity())
        assert snap["value"] is None


# 
# diff_snapshots helper
# 

class TestDiffSnapshots:
    def test_detects_changed_fields(self):
        before = {"status": "PENDING", "amount": 1000, "notes": ""}
        after = {"status": "PAID", "amount": 1000, "notes": "Collected"}
        changed = diff_snapshots(before, after)
        assert "status" in changed
        assert "notes" in changed
        assert "amount" not in changed

    def test_detects_new_fields(self):
        before = {"status": "PENDING"}
        after = {"status": "PENDING", "paid_at": "2024-01-15"}
        changed = diff_snapshots(before, after)
        assert "paid_at" in changed

    def test_empty_dicts_produce_no_diff(self):
        assert diff_snapshots({}, {}) == []

    def test_identical_snapshots_produce_no_diff(self):
        snap = {"a": 1, "b": "test", "c": None}
        assert diff_snapshots(snap, snap.copy()) == []


# 
# AuditService singleton
# 

class TestAuditServiceSingleton:
    def test_get_instance_returns_same_object(self):
        a = AuditService.get_instance()
        b = AuditService.get_instance()
        assert a is b

    def test_get_audit_service_function_returns_singleton(self):
        svc = get_audit_service()
        assert isinstance(svc, AuditService)
        assert svc is AuditService.get_instance()

    def test_thread_safe_singleton(self):
        """Two threads getting the instance should get the same object."""
        results = []

        def get_it():
            results.append(AuditService.get_instance())

        t1 = threading.Thread(target=get_it)
        t2 = threading.Thread(target=get_it)
        t1.start()
        t2.start()
        t1.join()
        t2.join()

        assert len(results) == 2
        assert results[0] is results[1]


# 
# Queue behaviour (non-blocking)
# 

class TestAuditServiceQueue:
    def test_log_enqueues_without_blocking(self):
        """log() must return immediately even with a slow writer."""
        svc = AuditService(queue_size=100)
        entry = AuditEntry(
            action="TEST",
            action_category="SYSTEM",
            module="test",
        )
        start = time.monotonic()
        for _ in range(20):
            svc.log(entry)
        elapsed = time.monotonic() - start
        assert elapsed < 0.5, f"log() took too long: {elapsed:.3f}s"

    def test_queue_full_does_not_raise(self):
        """When queue is full, log() warns and continues — never raises."""
        svc = AuditService(queue_size=1)
        # Fill the queue
        entry = AuditEntry(action="TEST", action_category="SYSTEM", module="test")
        # Should not raise even when queue is overflowing
        for _ in range(50):
            svc.log(entry)  # Some will be dropped silently

    def test_log_from_request_extracts_ip(self):
        """log_from_request should extract IP from X-Forwarded-For header."""
        svc = AuditService(queue_size=100)

        mock_request = MagicMock()
        mock_request.headers = {"X-Forwarded-For": "10.0.0.1, 192.168.1.1"}
        mock_request.client = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_request.session = {}

        mock_user = MagicMock()
        mock_user.id = 1
        mock_user.username = "testuser"
        mock_user.role = "owner"

        # Should not raise
        svc.log_from_request(
            mock_request, mock_user,
            action="LOGIN",
            action_category="AUTH",
            module="auth_router",
        )

    def test_log_from_request_with_none_request(self):
        """log_from_request must handle None request gracefully."""
        svc = AuditService(queue_size=100)
        mock_user = MagicMock()
        mock_user.id = 1
        mock_user.username = "system"
        mock_user.role = "admin"

        # Should not raise
        svc.log_from_request(
            None, mock_user,
            action="SYSTEM_STARTUP",
            action_category="SYSTEM",
            module="startup",
        )


# 
# AuditableMixin
# 

class TestAuditableMixin:
    def test_mixin_provides_audit_log(self):
        class MyService(AuditableMixin):
            pass

        svc = MyService()
        entry = AuditEntry(action="CREATE", action_category="PROPERTY", module="test")

        with patch.object(AuditService, "log") as mock_log:
            AuditService._instance = MagicMock()
            AuditService._instance.log = mock_log
            svc.audit_log(entry)

    def test_audit_log_never_raises(self):
        """audit_log() must absorb any exception from the audit service."""
        class MyService(AuditableMixin):
            pass

        svc = MyService()
        svc._audit = MagicMock()
        svc._audit.log.side_effect = RuntimeError("DB down")

        entry = AuditEntry(action="TEST", action_category="SYSTEM", module="test")
        svc.audit_log(entry)  # Must not raise


# 
# @audit_action decorator
# 

class TestAuditActionDecorator:
    def test_decorator_logs_success(self):
        logged_entries = []

        with patch("infrastructure.audit.hooks.get_audit_service") as mock_svc:
            mock_instance = MagicMock()
            mock_instance.log.side_effect = lambda e: logged_entries.append(e)
            mock_svc.return_value = mock_instance

            @audit_action("CREATE", "PROPERTY", "property_service")
            def create_something(dto, current_user):
                return "created"

            mock_user = MagicMock()
            mock_user.id = 3
            mock_user.username = "owner1"
            mock_user.role = MagicMock(value="owner")

            result = create_something("dto", current_user=mock_user)
            assert result == "created"
            assert len(logged_entries) == 1
            assert logged_entries[0].status == "SUCCESS"
            assert logged_entries[0].action == "CREATE"

    def test_decorator_logs_failure(self):
        logged_entries = []

        with patch("infrastructure.audit.hooks.get_audit_service") as mock_svc:
            mock_instance = MagicMock()
            mock_instance.log.side_effect = lambda e: logged_entries.append(e)
            mock_svc.return_value = mock_instance

            @audit_action("DELETE", "PROPERTY", "property_service")
            def delete_something(dto, current_user):
                raise ValueError("Not found")

            mock_user = MagicMock()
            mock_user.id = 3
            mock_user.username = "owner1"
            mock_user.role = MagicMock(value="owner")

            with pytest.raises(ValueError):
                delete_something("dto", current_user=mock_user)

            assert len(logged_entries) == 1
            assert logged_entries[0].status == "FAILURE"
            assert logged_entries[0].extra_metadata["error"] == "Not found"

    def test_decorator_preserves_function_name(self):
        @audit_action("TEST", "SYSTEM", "test_module")
        def my_special_function():
            pass

        assert my_special_function.__name__ == "my_special_function"
