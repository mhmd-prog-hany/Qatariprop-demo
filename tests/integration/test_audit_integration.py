"""
tests/integration/test_audit_integration.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Integration tests for the Audit Log system against a real PostgreSQL DB.

These tests require a running PostgreSQL instance.
Run with: pytest tests/integration/test_audit_integration.py -v

Uses the conftest pg_engine and db_session fixtures which wrap everything
in savepoints (rolled back after each test — fast and clean).
"""
from __future__ import annotations

from datetime import datetime, timedelta

import pytest

from infrastructure.audit import AuditEntry, AuditService
from infrastructure.database.models.audit_model import AuditLogORM


# 
# Direct ORM write tests (bypassing the background queue)
# 

@pytest.mark.integration
class TestAuditORM:
    """Test AuditLogORM persistence directly."""

    def test_create_and_read_audit_record(self, db_session):
        record = AuditLogORM(
            actor_id=1,
            actor_username="testowner",
            actor_role="owner",
            actor_ip="192.168.1.10",
            owner_id=1,
            action="CREATE",
            action_category="PROPERTY",
            module="property_service",
            severity="INFO",
            status="SUCCESS",
            resource_type="Property",
            resource_id="42",
            resource_label="Property: Lusail Villa",
            description="Property created",
            description_ar="تم إنشاء العقار",
            before_snapshot=None,
            after_snapshot={"name": "Lusail Villa", "status": "ACTIVE"},
            changed_fields=["name", "status"],
        )
        db_session.add(record)
        db_session.flush()

        assert record.id is not None
        loaded = db_session.query(AuditLogORM).filter(AuditLogORM.id == record.id).first()
        assert loaded is not None
        assert loaded.actor_username == "testowner"
        assert loaded.action_category == "PROPERTY"
        assert loaded.after_snapshot["name"] == "Lusail Villa"
        assert loaded.changed_fields == ["name", "status"]

    def test_sensitive_fields_redacted_before_write(self, db_session):
        """Verify that _sanitise_snapshot redacts secrets at the service layer."""
        from infrastructure.audit import _sanitise_snapshot

        dirty_snapshot = {
            "username": "alice",
            "password": "supersecret",
            "amount": 5000,
        }
        clean = _sanitise_snapshot(dirty_snapshot)
        assert clean["password"] == "***REDACTED***"
        assert clean["username"] == "alice"
        assert clean["amount"] == 5000

    def test_bulk_insert_performance(self, db_session):
        """Inserting 100 audit records should complete quickly."""
        import time
        records = [
            AuditLogORM(
                actor_username=f"user_{i}",
                actor_role="owner",
                action="VIEW",
                action_category="PROPERTY",
                module="property_service",
                owner_id=i % 5,
                severity="INFO",
                status="SUCCESS",
            )
            for i in range(100)
        ]
        start = time.monotonic()
        db_session.add_all(records)
        db_session.flush()
        elapsed = time.monotonic() - start
        assert elapsed < 3.0, f"Bulk insert too slow: {elapsed:.2f}s"

    def test_immutability_principle(self, db_session):
        """
        Audit records should never be updated in production flow.
        This test verifies there is no UPDATE exposed via the public API.
        """
        from infrastructure.audit import AuditService

        svc = AuditService.__new__(AuditService)
        # Verify no update/delete methods exist
        public_methods = [m for m in dir(svc) if not m.startswith("_")]
        assert "update" not in public_methods
        assert "delete" not in public_methods
        assert "patch" not in public_methods


@pytest.mark.integration
class TestAuditServiceQuery:
    """Test the query() method against a real DB."""

    def _populate(self, session, owner_id: int, n: int) -> list[AuditLogORM]:
        records = []
        actions = ["CREATE", "UPDATE", "DELETE", "LOGIN"]
        categories = ["PROPERTY", "TENANT", "PAYMENT", "AUTH"]
        severities = ["INFO", "INFO", "WARNING", "CRITICAL"]

        for i in range(n):
            r = AuditLogORM(
                actor_id=owner_id,
                actor_username=f"user_{owner_id}",
                actor_role="owner",
                owner_id=owner_id,
                action=actions[i % len(actions)],
                action_category=categories[i % len(categories)],
                module="test_module",
                severity=severities[i % len(severities)],
                status="SUCCESS" if i % 5 != 0 else "FAILURE",
                resource_type="Property",
                resource_id=str(i),
                resource_label=f"Property #{i}",
                description=f"Test action {i}",
            )
            records.append(r)
        session.add_all(records)
        session.flush()
        return records

    def test_query_filters_by_owner(self, db_session):
        self._populate(db_session, owner_id=100, n=10)
        self._populate(db_session, owner_id=200, n=5)

        svc = AuditService.__new__(AuditService)
        records, total = svc.query(db_session, owner_id=100, is_admin=False)
        assert total == 10
        assert all(r.owner_id == 100 for r in records)

    def test_query_filters_by_category(self, db_session):
        self._populate(db_session, owner_id=101, n=8)

        svc = AuditService.__new__(AuditService)
        records, total = svc.query(
            db_session, owner_id=101,
            action_category="PROPERTY", is_admin=False
        )
        assert all(r.action_category == "PROPERTY" for r in records)

    def test_query_filters_by_severity(self, db_session):
        self._populate(db_session, owner_id=102, n=8)

        svc = AuditService.__new__(AuditService)
        records, total = svc.query(
            db_session, owner_id=102,
            severity="CRITICAL", is_admin=False
        )
        assert all(r.severity == "CRITICAL" for r in records)

    def test_query_pagination(self, db_session):
        self._populate(db_session, owner_id=103, n=20)

        svc = AuditService.__new__(AuditService)
        page1, total = svc.query(db_session, owner_id=103, page=1, page_size=5, is_admin=False)
        page2, _ = svc.query(db_session, owner_id=103, page=2, page_size=5, is_admin=False)

        assert total == 20
        assert len(page1) == 5
        assert len(page2) == 5
        # No overlap
        ids1 = {r.id for r in page1}
        ids2 = {r.id for r in page2}
        assert ids1.isdisjoint(ids2)

    def test_query_text_search(self, db_session):
        owner_id = 104
        r1 = AuditLogORM(
            actor_username="searchable_user", actor_role="owner",
            action="CREATE", action_category="PROPERTY", module="test",
            owner_id=owner_id, severity="INFO", status="SUCCESS",
            description="Created property Lusail Compound"
        )
        r2 = AuditLogORM(
            actor_username="other_user", actor_role="owner",
            action="DELETE", action_category="TENANT", module="test",
            owner_id=owner_id, severity="INFO", status="SUCCESS",
            description="Deleted tenant record"
        )
        db_session.add_all([r1, r2])
        db_session.flush()

        svc = AuditService.__new__(AuditService)
        records, total = svc.query(
            db_session, owner_id=owner_id,
            search="Lusail", is_admin=False
        )
        assert total == 1
        assert records[0].description == "Created property Lusail Compound"

    def test_query_date_range(self, db_session):
        owner_id = 105
        now = datetime.utcnow()

        old = AuditLogORM(
            actor_username="user", actor_role="owner",
            action="CREATE", action_category="SYSTEM", module="test",
            owner_id=owner_id, severity="INFO", status="SUCCESS",
            occurred_at=now - timedelta(days=30),
        )
        recent = AuditLogORM(
            actor_username="user", actor_role="owner",
            action="UPDATE", action_category="SYSTEM", module="test",
            owner_id=owner_id, severity="INFO", status="SUCCESS",
            occurred_at=now,
        )
        db_session.add_all([old, recent])
        db_session.flush()

        svc = AuditService.__new__(AuditService)
        records, total = svc.query(
            db_session, owner_id=owner_id,
            date_from=now - timedelta(days=1),
            is_admin=False
        )
        assert total == 1
        assert records[0].action == "UPDATE"

    def test_admin_sees_all_tenants(self, db_session):
        self._populate(db_session, owner_id=200, n=5)
        self._populate(db_session, owner_id=201, n=5)

        svc = AuditService.__new__(AuditService)
        # Admin query (is_admin=True) — should see records from multiple owners
        records, total = svc.query(db_session, owner_id=200, is_admin=True, page_size=100)
        # At least both owners' records should be visible (plus any other test data)
        assert total >= 10

    def test_get_stats_returns_correct_shape(self, db_session):
        owner_id = 300
        self._populate(db_session, owner_id=owner_id, n=12)

        svc = AuditService.__new__(AuditService)
        stats = svc.get_stats(db_session, owner_id=owner_id)

        assert "total" in stats
        assert "critical_count" in stats
        assert "failure_count" in stats
        assert "categories" in stats
        assert isinstance(stats["categories"], dict)
        assert stats["total"] >= 12
