"""
tests/enterprise/test_enterprise_features.py
==============================================
Comprehensive unit + integration tests for all 6 Enterprise Premium features.

Tests are written with pytest + SQLAlchemy in-memory SQLite.
No external services required — fully self-contained.
"""
from __future__ import annotations


import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# ---------------------------------------------------------------------------
# DB Setup
# ---------------------------------------------------------------------------

@pytest.fixture(scope="module")
def engine():
    """In-memory SQLite engine with all enterprise tables."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
    )
    # Enable FK support in SQLite
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_conn, connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    # Create all tables
    from infrastructure.database.base import Base
    import infrastructure.database.models  # noqa: F401 — registers all ORM classes
    Base.metadata.create_all(engine)
    return engine


@pytest.fixture
def session(engine):
    Session = sessionmaker(bind=engine)
    sess = Session()
    yield sess
    sess.rollback()
    sess.close()


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _make_user(session, role: str = "owner") -> object:
    """Create a minimal user row in the users table."""
    from sqlalchemy import text
    result = session.execute(
        text(
            "INSERT INTO users (username, email, password_hash, role, is_active) "
            "VALUES (:u, :e, :p, :r, 1)"
        ),
        {"u": f"user_{id(session)}", "e": f"u{id(session)}@test.qa", "p": "hash", "r": role},
    )
    session.flush()
    return result.lastrowid


# ===========================================================================
# FEATURE 1: Enterprise Multi-Tenant 2.0
# ===========================================================================

class TestCompanyService:
    def test_provision_company_creates_row(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        result = svc.provision_company(
            owner_user_id=uid,
            name="Test Corp",
            subscription_plan="professional",
            trial_days=14,
        )
        assert result["company_id"] > 0
        assert result["slug"] == "test-corp"
        assert result["subscription_plan"] == "professional"

    def test_provision_creates_default_settings(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        from infrastructure.database.models.enterprise_models import CompanySettingsORM
        uid = _make_user(session)
        svc = CompanyService(session)
        result = svc.provision_company(owner_user_id=uid, name="Settings Corp")
        settings = session.query(CompanySettingsORM).filter_by(company_id=result["company_id"]).first()
        assert settings is not None
        assert settings.default_currency == "QAR"

    def test_suspend_and_activate(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        r = svc.provision_company(owner_user_id=uid, name="Suspend Corp")
        cid = r["company_id"]

        res = svc.suspend_company(cid, "Non-payment", uid)
        assert res["success"]
        overview = svc.get_company_overview(cid)
        assert overview["status"] == "suspended"

        res = svc.activate_company(cid, uid)
        assert res["success"]
        overview = svc.get_company_overview(cid)
        assert overview["status"] == "active"

    def test_upgrade_plan(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        r = svc.provision_company(owner_user_id=uid, name="Upgrade Corp")
        res = svc.upgrade_plan(r["company_id"], "enterprise", "annual")
        assert res["success"]
        assert res["new_plan"] == "enterprise"

    def test_feature_flags(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        r = svc.provision_company(owner_user_id=uid, name="Flag Corp")
        cid = r["company_id"]

        svc.set_feature_flag(cid, "workflow_engine", True, enabled_by=uid)
        flags = svc.get_feature_flags(cid)
        assert flags["workflow_engine"] is True

        svc.set_feature_flag(cid, "workflow_engine", False)
        flags = svc.get_feature_flags(cid)
        assert flags["workflow_engine"] is False

    def test_usage_analytics(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        r = svc.provision_company(owner_user_id=uid, name="Analytics Corp")
        cid = r["company_id"]

        svc.record_usage(cid, api_calls=100, logins=5)
        svc.record_usage(cid, api_calls=50, logins=3)

        analytics = svc.get_usage_analytics(cid, days=1)
        assert analytics["totals"]["api_calls"] == 150
        assert analytics["totals"]["logins"] == 8

    def test_update_settings(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        r = svc.provision_company(owner_user_id=uid, name="Settings2 Corp")
        cid = r["company_id"]

        svc.update_settings(cid, {"primary_color": "#ff0000", "default_language": "en"})
        settings = svc.get_settings(cid)
        assert settings["primary_color"] == "#ff0000"
        assert settings["default_language"] == "en"

    def test_archive_company(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        r = svc.provision_company(owner_user_id=uid, name="Archive Corp")
        res = svc.archive_company(r["company_id"], uid)
        assert res["success"]
        overview = svc.get_company_overview(r["company_id"])
        assert overview["status"] == "archived"

    def test_slug_uniqueness(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        r1 = svc.provision_company(owner_user_id=uid, name="Dupe Corp")
        r2 = svc.provision_company(owner_user_id=uid, name="Dupe Corp")
        assert r1["slug"] != r2["slug"]

    def test_list_companies(self, session):
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        svc.provision_company(owner_user_id=uid, name="List Corp A")
        svc.provision_company(owner_user_id=uid, name="List Corp B")
        result = svc.list_companies(limit=100)
        assert result["total"] >= 2


# ===========================================================================
# FEATURE 2: Enterprise Security — 2FA
# ===========================================================================

class TestTwoFactorService:
    def test_begin_enrollment(self, session):
        from infrastructure.enterprise.security.two_factor_service import TwoFactorService
        uid = _make_user(session)
        svc = TwoFactorService(session)
        result = svc.begin_totp_enrollment(uid, "testuser")
        assert "secret" in result
        assert "qr_uri" in result
        assert result["qr_uri"].startswith("otpauth://totp/")

    def test_confirm_enrollment_with_valid_code(self, session):
        from infrastructure.enterprise.security.two_factor_service import (
            TwoFactorService, _totp,
        )
        uid = _make_user(session)
        svc = TwoFactorService(session)
        enroll = svc.begin_totp_enrollment(uid, "testuser2")
        secret = enroll["secret"]

        # Generate a valid code
        code = str(_totp(secret)).zfill(6)
        result = svc.confirm_totp_enrollment(uid, code)
        assert result["success"] is True
        assert "backup_codes" in result
        assert len(result["backup_codes"]) == 10

    def test_confirm_enrollment_with_invalid_code(self, session):
        from infrastructure.enterprise.security.two_factor_service import TwoFactorService
        uid = _make_user(session)
        svc = TwoFactorService(session)
        svc.begin_totp_enrollment(uid, "badcode_user")
        result = svc.confirm_totp_enrollment(uid, "000000")
        assert result["success"] is False

    def test_verify_valid_totp(self, session):
        from infrastructure.enterprise.security.two_factor_service import (
            TwoFactorService, _totp,
        )
        uid = _make_user(session)
        svc = TwoFactorService(session)
        enroll = svc.begin_totp_enrollment(uid, "verify_user")
        secret = enroll["secret"]
        code = str(_totp(secret)).zfill(6)
        svc.confirm_totp_enrollment(uid, code)

        # Verify again (new window)
        new_code = str(_totp(secret)).zfill(6)
        result = svc.verify_2fa(uid, new_code)
        assert result["success"] is True

    def test_verify_backup_code(self, session):
        from infrastructure.enterprise.security.two_factor_service import (
            TwoFactorService, _totp,
        )
        uid = _make_user(session)
        svc = TwoFactorService(session)
        enroll = svc.begin_totp_enrollment(uid, "backup_user")
        code = str(_totp(enroll["secret"])).zfill(6)
        confirm = svc.confirm_totp_enrollment(uid, code)
        backup = confirm["backup_codes"][0]

        result = svc.verify_2fa(uid, backup)
        assert result["success"] is True
        assert result["used_backup"] is True

    def test_lockout_after_failed_attempts(self, session):
        from infrastructure.enterprise.security.two_factor_service import (
            TwoFactorService, _totp,
        )
        uid = _make_user(session)
        svc = TwoFactorService(session)
        enroll = svc.begin_totp_enrollment(uid, "lock_user")
        code = str(_totp(enroll["secret"])).zfill(6)
        svc.confirm_totp_enrollment(uid, code)

        for _ in range(5):
            svc.verify_2fa(uid, "999999")

        result = svc.verify_2fa(uid, "999999")
        assert result["success"] is False
        assert "locked" in result["error"].lower()

    def test_admin_reset_2fa(self, session):
        from infrastructure.enterprise.security.two_factor_service import (
            TwoFactorService, _totp,
        )
        uid = _make_user(session)
        admin_uid = _make_user(session, "admin")
        svc = TwoFactorService(session)
        enroll = svc.begin_totp_enrollment(uid, "reset_user")
        code = str(_totp(enroll["secret"])).zfill(6)
        svc.confirm_totp_enrollment(uid, code)

        result = svc.admin_reset_2fa(uid, admin_uid)
        assert result["success"] is True

        status = svc.get_2fa_status(uid)
        assert status["enabled"] is False

    def test_device_trust_lifecycle(self, session):
        from infrastructure.enterprise.security.two_factor_service import TwoFactorService
        uid = _make_user(session)
        svc = TwoFactorService(session)

        fp = svc.trust_device(uid, "Chrome", "Chrome", "Windows", "1.2.3.4")
        assert fp
        assert svc.is_device_trusted(uid, fp) is True

        devices = svc.get_trusted_devices(uid)
        assert len(devices) >= 1

        device_id = devices[0]["id"]
        svc.revoke_trusted_device(uid, device_id)
        assert svc.is_device_trusted(uid, fp) is False

    def test_backup_code_regeneration(self, session):
        from infrastructure.enterprise.security.two_factor_service import (
            TwoFactorService, _totp,
        )
        uid = _make_user(session)
        svc = TwoFactorService(session)
        enroll = svc.begin_totp_enrollment(uid, "regen_user")
        secret = enroll["secret"]
        code = str(_totp(secret)).zfill(6)
        svc.confirm_totp_enrollment(uid, code)

        new_code = str(_totp(secret)).zfill(6)
        result = svc.regenerate_backup_codes(uid, new_code)
        assert result["success"] is True
        assert len(result["backup_codes"]) == 10


# ===========================================================================
# FEATURE 3: White Label Platform
# ===========================================================================

class TestWhiteLabelService:
    def _provision_company(self, session) -> int:
        from infrastructure.enterprise.tenant_management.company_service import CompanyService
        uid = _make_user(session)
        svc = CompanyService(session)
        return svc.provision_company(owner_user_id=uid, name=f"WL Corp {id(session)}")["company_id"]

    def test_create_and_get_brand(self, session):
        from infrastructure.enterprise.white_label.white_label_service import WhiteLabelService
        cid = self._provision_company(session)
        svc = WhiteLabelService(session)
        svc.create_or_update_brand(cid, {
            "brand_name": "My Brand",
            "brand_name_ar": "علامتي",
            "color_primary": "#123456",
        })
        brand = svc.get_brand_as_dict(cid)
        assert brand is not None
        assert brand["brand_name"] == "My Brand"
        assert brand["colors"]["primary"] == "#123456"

    def test_css_variables_generated(self, session):
        from infrastructure.enterprise.white_label.white_label_service import WhiteLabelService
        cid = self._provision_company(session)
        svc = WhiteLabelService(session)
        svc.create_or_update_brand(cid, {
            "brand_name": "CSS Corp",
            "color_primary": "#aabbcc",
        })
        css = svc.generate_css_bundle(cid)
        assert "--color-primary: #aabbcc" in css
        assert ":root {" in css

    def test_add_and_verify_domain(self, session):
        from infrastructure.enterprise.white_label.white_label_service import WhiteLabelService
        cid = self._provision_company(session)
        svc = WhiteLabelService(session)

        result = svc.add_domain(cid, f"test{id(session)}.example.com", "custom")
        assert result["success"] is True
        did = result["id"]

        verify_result = svc.verify_domain(did, cid)
        assert verify_result["success"] is True

        domains = svc.list_domains(cid)
        assert any(d["id"] == did and d["is_verified"] for d in domains)

    def test_subdomain_auto_verified(self, session):
        from infrastructure.enterprise.white_label.white_label_service import WhiteLabelService
        cid = self._provision_company(session)
        svc = WhiteLabelService(session)
        result = svc.add_domain(cid, f"sub{id(session)}.qatariprop.qa", "subdomain")
        assert result["is_verified"] is True

    def test_duplicate_domain_rejected(self, session):
        from infrastructure.enterprise.white_label.white_label_service import WhiteLabelService
        cid = self._provision_company(session)
        svc = WhiteLabelService(session)
        domain = f"unique{id(session)}.example.com"
        svc.add_domain(cid, domain, "custom")
        result = svc.add_domain(cid, domain, "custom")
        assert result["success"] is False

    def test_theme_lifecycle(self, session):
        from infrastructure.enterprise.white_label.white_label_service import WhiteLabelService
        cid = self._provision_company(session)
        svc = WhiteLabelService(session)

        result = svc.create_theme(cid, "Dark Theme", "dark", {"--bg": "#111"})
        assert result["success"] is True
        tid = result["id"]

        assert svc.activate_theme(tid, cid) is True
        themes = svc.list_themes(cid)
        active = [t for t in themes if t["id"] == tid and t["is_active"]]
        assert len(active) == 1

    def test_brand_update_is_idempotent(self, session):
        from infrastructure.enterprise.white_label.white_label_service import WhiteLabelService
        cid = self._provision_company(session)
        svc = WhiteLabelService(session)
        svc.create_or_update_brand(cid, {"brand_name": "V1"})
        svc.create_or_update_brand(cid, {"brand_name": "V2"})
        brand = svc.get_brand_as_dict(cid)
        assert brand["brand_name"] == "V2"


# ===========================================================================
# FEATURE 4: Enterprise API Platform
# ===========================================================================

class TestAPIKeyService:
    def test_create_and_validate_api_key(self, session):
        from infrastructure.enterprise.api_platform.api_key_service import APIKeyService
        uid = _make_user(session)
        svc = APIKeyService(session)

        result = svc.create_api_key(uid, "Test Key", ["read", "properties:read"])
        assert result["success"] is True
        assert result["plaintext_key"].startswith("qp_live_")
        result["key_last4"]
        full_key = result["plaintext_key"]

        info = svc.validate_api_key(full_key)
        assert info is not None
        assert info["owner_user_id"] == uid
        assert "read" in info["scopes"]

    def test_invalid_key_rejected(self, session):
        from infrastructure.enterprise.api_platform.api_key_service import APIKeyService
        _make_user(session)
        svc = APIKeyService(session)
        assert svc.validate_api_key("qp_live_notavalidkey") is None
        assert svc.validate_api_key("") is None
        assert svc.validate_api_key("Bearer token123") is None

    def test_invalid_scope_rejected(self, session):
        from infrastructure.enterprise.api_platform.api_key_service import APIKeyService
        uid = _make_user(session)
        svc = APIKeyService(session)
        result = svc.create_api_key(uid, "Bad Scope Key", ["nonexistent_scope"])
        assert result["success"] is False

    def test_revoke_key(self, session):
        from infrastructure.enterprise.api_platform.api_key_service import APIKeyService
        uid = _make_user(session)
        svc = APIKeyService(session)
        result = svc.create_api_key(uid, "Revoke Me", ["read"])
        full_key = result["plaintext_key"]

        svc.revoke_api_key(result["id"], uid, "no longer needed")
        assert svc.validate_api_key(full_key) is None

    def test_list_api_keys(self, session):
        from infrastructure.enterprise.api_platform.api_key_service import APIKeyService
        uid = _make_user(session)
        svc = APIKeyService(session)
        svc.create_api_key(uid, "Key A", ["read"])
        svc.create_api_key(uid, "Key B", ["write"])
        keys = svc.list_api_keys(uid)
        names = [k["key_name"] for k in keys]
        assert "Key A" in names
        assert "Key B" in names

    def test_has_scope_check(self, session):
        from infrastructure.enterprise.api_platform.api_key_service import APIKeyService
        from infrastructure.database.models.enterprise_models import APIKeyORM
        uid = _make_user(session)
        svc = APIKeyService(session)
        result = svc.create_api_key(uid, "Scope Test", ["read", "payments:read"])
        key_obj = session.query(APIKeyORM).filter_by(id=result["id"]).first()
        assert key_obj.has_scope("read") is True
        assert key_obj.has_scope("payments:read") is True
        assert key_obj.has_scope("admin") is False


class TestWebhookService:
    def test_register_and_list_webhook(self, session):
        from infrastructure.enterprise.api_platform.api_key_service import WebhookService
        uid = _make_user(session)
        svc = WebhookService(session)
        result = svc.register_webhook(
            uid, "https://example.com/hook",
            ["lease.created", "payment.received"],
        )
        assert "id" in result
        assert "signing_secret" in result

        hooks = svc.list_webhooks(uid)
        assert any(h["id"] == result["id"] for h in hooks)

    def test_delete_webhook(self, session):
        from infrastructure.enterprise.api_platform.api_key_service import WebhookService
        uid = _make_user(session)
        svc = WebhookService(session)
        result = svc.register_webhook(uid, "https://example.com/del", ["*"])
        assert svc.delete_webhook(result["id"], uid) is True
        hooks = svc.list_webhooks(uid)
        assert not any(h["id"] == result["id"] for h in hooks)

    def test_event_subscription_matching(self, session):
        from infrastructure.database.models.enterprise_models import WebhookEndpointORM
        uid = _make_user(session)
        from infrastructure.enterprise.api_platform.api_key_service import WebhookService
        svc = WebhookService(session)
        result = svc.register_webhook(uid, "https://example.com/events", ["lease.created", "payment.*"])
        endpoint = session.query(WebhookEndpointORM).filter_by(id=result["id"]).first()
        assert endpoint.subscribes_to("lease.created") is True
        assert endpoint.subscribes_to("maintenance.updated") is False


# ===========================================================================
# FEATURE 5: Unified Notification Center
# ===========================================================================

class TestNotificationService:
    def test_send_in_app_notification(self, session):
        from infrastructure.enterprise.notification_center.notification_service import NotificationService
        uid = _make_user(session)
        svc = NotificationService(session)
        nid = svc.send(
            owner_user_id=uid,
            recipient_user_id=uid,
            notification_type="test",
            channel="in_app",
            title="Test Notification",
            body="This is a test.",
        )
        assert nid > 0

    def test_inbox_retrieval(self, session):
        from infrastructure.enterprise.notification_center.notification_service import NotificationService
        uid = _make_user(session)
        svc = NotificationService(session)
        svc.send(owner_user_id=uid, recipient_user_id=uid,
                 notification_type="test", channel="in_app",
                 title="Inbox Test 1", body="Body 1")
        svc.send(owner_user_id=uid, recipient_user_id=uid,
                 notification_type="test", channel="in_app",
                 title="Inbox Test 2", body="Body 2")
        result = svc.get_inbox(uid)
        assert result["total"] >= 2
        assert result["unread_count"] >= 2

    def test_mark_read(self, session):
        from infrastructure.enterprise.notification_center.notification_service import NotificationService
        uid = _make_user(session)
        svc = NotificationService(session)
        nid = svc.send(owner_user_id=uid, recipient_user_id=uid,
                       notification_type="test", channel="in_app",
                       title="Read Test", body="Mark me.")
        assert svc.mark_read(uid, nid) is True
        result = svc.get_inbox(uid, unread_only=True)
        ids = [m["id"] for m in result["messages"]]
        assert nid not in ids

    def test_mark_all_read(self, session):
        from infrastructure.enterprise.notification_center.notification_service import NotificationService
        uid = _make_user(session)
        svc = NotificationService(session)
        for i in range(3):
            svc.send(owner_user_id=uid, recipient_user_id=uid,
                     notification_type="batch", channel="in_app",
                     title=f"Batch {i}", body="body")
        count = svc.mark_all_read(uid)
        assert count >= 3
        result = svc.get_inbox(uid, unread_only=True)
        assert result["unread_count"] == 0

    def test_preference_controls_channel(self, session):
        from infrastructure.enterprise.notification_center.notification_service import NotificationService
        uid = _make_user(session)
        svc = NotificationService(session)
        svc.update_preference(uid, "promo", {"in_app": False, "email": False})
        nid = svc.send(owner_user_id=uid, recipient_user_id=uid,
                       notification_type="promo", channel="in_app",
                       title="Suppressed", body="Should not appear.")
        assert nid == -1

    def test_smart_notification_lease_expiring(self, session):
        from infrastructure.enterprise.notification_center.notification_service import NotificationService
        uid = _make_user(session)
        svc = NotificationService(session)
        nid = svc.notify_lease_expiring(
            owner_user_id=uid,
            contract_id=42,
            tenant_name="Ahmed Al Rashidi",
            property_name="Villa 7",
            days_remaining=5,
        )
        assert nid > 0

    def test_broadcast(self, session):
        from infrastructure.enterprise.notification_center.notification_service import NotificationService
        uid1 = _make_user(session)
        uid2 = _make_user(session)
        uid3 = _make_user(session)
        owner = _make_user(session)
        svc = NotificationService(session)
        result = svc.broadcast(
            owner_user_id=owner,
            title="Broadcast Test",
            body="Hello all.",
            target_user_ids=[uid1, uid2, uid3],
        )
        assert result["recipients"] == 3
        assert result["sent"] >= 3

    def test_get_set_preferences(self, session):
        from infrastructure.enterprise.notification_center.notification_service import NotificationService
        uid = _make_user(session)
        svc = NotificationService(session)
        svc.update_preference(uid, "maintenance_update", {"in_app": True, "email": False, "sms": False})
        prefs = svc.get_preferences(uid)
        pref = next((p for p in prefs if p["notification_type"] == "maintenance_update"), None)
        assert pref is not None
        assert pref["email"] is False


# ===========================================================================
# FEATURE 6: Workflow & Approvals Engine
# ===========================================================================

class TestWorkflowService:
    def _create_workflow(self, session, uid: int) -> int:
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        svc = WorkflowService(session)
        result = svc.create_workflow_definition(
            owner_user_id=uid,
            name="Lease Approval",
            workflow_type="lease_approval",
            steps=[
                {"name": "Manager Review", "approver_type": "user",
                 "approver_user_id": uid, "sla_hours": 24},
                {"name": "Director Sign-off", "approver_type": "user",
                 "approver_user_id": uid, "sla_hours": 48},
            ],
            sla_hours=72,
        )
        return result["id"]

    def test_create_workflow_definition(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        from infrastructure.database.models.enterprise_models import WorkflowDefinitionORM, WorkflowStepORM
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        wf = session.query(WorkflowDefinitionORM).filter_by(id=wf_id).first()
        assert wf is not None
        assert wf.workflow_type == "lease_approval"
        steps = session.query(WorkflowStepORM).filter_by(workflow_id=wf_id).all()
        assert len(steps) == 2

    def test_start_workflow(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        result = svc.start_workflow(
            workflow_id=wf_id,
            owner_user_id=uid,
            initiated_by_user_id=uid,
            entity_type="contract",
            entity_id=1,
            title="Lease #C001 Approval",
        )
        assert result["instance_id"] > 0
        assert result["reference_number"].startswith("WF-")
        assert result["task_id"] > 0

    def test_approve_advances_to_next_step(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        start = svc.start_workflow(
            workflow_id=wf_id, owner_user_id=uid,
            initiated_by_user_id=uid, entity_type="contract",
            entity_id=2, title="Test Approval",
        )
        result = svc.approve_task(start["task_id"], uid, "Looks good.")
        assert result["success"] is True
        assert result["workflow_completed"] is False
        assert result["next_task_id"] is not None

    def test_full_approval_completes_workflow(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        start = svc.start_workflow(
            workflow_id=wf_id, owner_user_id=uid,
            initiated_by_user_id=uid, entity_type="contract",
            entity_id=3, title="Full Approval",
        )
        # Step 1
        r1 = svc.approve_task(start["task_id"], uid, "Step 1 approved.")
        assert r1["success"] is True
        # Step 2
        r2 = svc.approve_task(r1["next_task_id"], uid, "Step 2 approved.")
        assert r2["success"] is True
        assert r2["workflow_completed"] is True
        assert r2["instance_status"] == "approved"

    def test_reject_terminates_workflow(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        start = svc.start_workflow(
            workflow_id=wf_id, owner_user_id=uid,
            initiated_by_user_id=uid, entity_type="contract",
            entity_id=4, title="Rejected Approval",
        )
        result = svc.reject_task(start["task_id"], uid, "Insufficient documentation.")
        assert result["success"] is True
        assert result["instance_status"] == "rejected"

    def test_cancel_workflow(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        start = svc.start_workflow(
            workflow_id=wf_id, owner_user_id=uid,
            initiated_by_user_id=uid, entity_type="contract",
            entity_id=5, title="Cancelled Approval",
        )
        result = svc.cancel_workflow(start["instance_id"], uid, "Withdrawn by requester.")
        assert result["success"] is True
        inst = svc.get_instance(start["instance_id"])
        assert inst["status"] == "cancelled"

    def test_get_my_tasks(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        svc.start_workflow(
            workflow_id=wf_id, owner_user_id=uid,
            initiated_by_user_id=uid, entity_type="contract",
            entity_id=6, title="My Task Test",
        )
        tasks = svc.get_my_tasks(uid)
        assert len(tasks) >= 1

    def test_audit_trail_populated(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        start = svc.start_workflow(
            workflow_id=wf_id, owner_user_id=uid,
            initiated_by_user_id=uid, entity_type="contract",
            entity_id=7, title="Audit Trail Test",
        )
        svc.approve_task(start["task_id"], uid, "Approved.")
        trail = svc.get_audit_trail(start["instance_id"])
        actions = [e["action"] for e in trail]
        assert "created" in actions
        assert "step_approved" in actions

    def test_list_instances(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        for i in range(3):
            svc.start_workflow(
                workflow_id=wf_id, owner_user_id=uid,
                initiated_by_user_id=uid, entity_type="contract",
                entity_id=100 + i, title=f"Instance {i}",
            )
        result = svc.list_instances(uid)
        assert result["total"] >= 3

    def test_workflow_reference_uniqueness(self, session):
        from infrastructure.enterprise.workflow_engine.workflow_service import WorkflowService
        uid = _make_user(session)
        wf_id = self._create_workflow(session, uid)
        svc = WorkflowService(session)
        r1 = svc.start_workflow(
            workflow_id=wf_id, owner_user_id=uid,
            initiated_by_user_id=uid, entity_type="expense",
            entity_id=200, title="Unique Ref 1",
        )
        r2 = svc.start_workflow(
            workflow_id=wf_id, owner_user_id=uid,
            initiated_by_user_id=uid, entity_type="expense",
            entity_id=201, title="Unique Ref 2",
        )
        assert r1["reference_number"] != r2["reference_number"]
