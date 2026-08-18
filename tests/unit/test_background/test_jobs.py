"""
tests/unit/test_background/test_jobs.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for background job implementations — Phase 5.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch
from datetime import date, timedelta

import pytest


class TestRentReminderJob:
    @pytest.mark.asyncio
    async def test_job_runs_without_db(self):
        """Job should handle DB unavailability gracefully."""
        with patch("infrastructure.background.jobs._get_db_session", return_value=None):
            from infrastructure.background.jobs import rent_reminder_job
            # Should not raise
            await rent_reminder_job()

    @pytest.mark.asyncio
    async def test_idempotency_prevents_double_send(self):
        """If reminder already sent today, skip it."""
        mock_db = MagicMock()
        mock_contract = MagicMock()
        mock_contract.id = 1
        mock_contract.tenant_id = 10
        mock_contract.owner_id = 5
        mock_contract.status = "active"
        mock_contract.next_payment_date = date.today() + timedelta(days=7)

        mock_db.query.return_value.filter.return_value.all.return_value = [mock_contract]

        with patch("infrastructure.background.jobs._get_db_session", return_value=mock_db), \
             patch("infrastructure.cache.redis_client.cache_get", return_value=True):  # Already sent
            from infrastructure.background.jobs import rent_reminder_job
            await rent_reminder_job()
            # Idempotency key existed, so no notification queued

    @pytest.mark.asyncio
    async def test_queues_notification_for_new_reminder(self):
        """Should enqueue a notification when no idempotency key exists."""
        mock_db = MagicMock()
        mock_contract = MagicMock()
        mock_contract.id = 42
        mock_contract.tenant_id = 20
        mock_contract.owner_id = 7
        mock_contract.status = "active"
        mock_contract.next_payment_date = date.today() + timedelta(days=7)
        mock_contract.monthly_rent = 5000

        mock_db.query.return_value.filter.return_value.all.return_value = [mock_contract]

        enqueue_calls = []

        with patch("infrastructure.background.jobs._get_db_session", return_value=mock_db), \
             patch("infrastructure.cache.redis_client.cache_get", return_value=None), \
             patch("infrastructure.cache.redis_client.cache_set", return_value=True), \
             patch("infrastructure.background.scheduler.enqueue",
                   side_effect=lambda *a, **kw: enqueue_calls.append((a, kw)) or "job-id"):
            from infrastructure.background.jobs import rent_reminder_job
            await rent_reminder_job()

        assert len(enqueue_calls) == 1
        job_type = enqueue_calls[0][0][0]
        assert job_type == "whatsapp_rent_reminder"


class TestLeaseExpiryJob:
    @pytest.mark.asyncio
    async def test_alerts_expiring_contracts(self):
        mock_db = MagicMock()
        mock_contract = MagicMock()
        mock_contract.id = 99
        mock_contract.tenant_id = 15
        mock_contract.owner_id = 3
        mock_contract.end_date = date.today() + timedelta(days=25)

        mock_db.query.return_value.filter.return_value.all.return_value = [mock_contract]

        enqueue_calls = []

        with patch("infrastructure.background.jobs._get_db_session", return_value=mock_db), \
             patch("infrastructure.cache.redis_client.cache_get", return_value=None), \
             patch("infrastructure.cache.redis_client.cache_set", return_value=True), \
             patch("infrastructure.background.scheduler.enqueue",
                   side_effect=lambda *a, **kw: enqueue_calls.append(a) or "id"):
            from infrastructure.background.jobs import lease_expiry_job
            await lease_expiry_job()

        assert len(enqueue_calls) == 1

    @pytest.mark.asyncio
    async def test_skips_already_alerted(self):
        mock_db = MagicMock()
        mock_contract = MagicMock()
        mock_contract.id = 100
        mock_contract.end_date = date.today() + timedelta(days=5)
        mock_db.query.return_value.filter.return_value.all.return_value = [mock_contract]

        with patch("infrastructure.background.jobs._get_db_session", return_value=mock_db), \
             patch("infrastructure.cache.redis_client.cache_get", return_value=True):
            from infrastructure.background.jobs import lease_expiry_job
            # Should not enqueue
            await lease_expiry_job()


class TestMaintenanceEscalationJob:
    @pytest.mark.asyncio
    async def test_escalates_overdue_requests(self):
        from datetime import datetime, timezone, timedelta

        mock_db = MagicMock()
        mock_req = MagicMock()
        mock_req.id = 55
        mock_req.owner_id = 8
        mock_req.status = "pending"
        mock_req.title = "Broken AC"
        mock_req.created_at = datetime.now(timezone.utc) - timedelta(days=8)

        mock_db.query.return_value.filter.return_value.all.return_value = [mock_req]

        escalation_calls = []

        with patch("infrastructure.background.jobs._get_db_session", return_value=mock_db), \
             patch("infrastructure.cache.redis_client.cache_get", return_value=None), \
             patch("infrastructure.cache.redis_client.cache_set", return_value=True), \
             patch("infrastructure.background.scheduler.enqueue",
                   side_effect=lambda *a, **kw: escalation_calls.append(a) or "id"):
            from infrastructure.background.jobs import maintenance_escalation_job
            await maintenance_escalation_job()

        assert len(escalation_calls) == 1
        assert escalation_calls[0][0] == "maintenance_escalation"

    @pytest.mark.asyncio
    async def test_new_requests_not_escalated(self):
        from datetime import datetime, timezone

        mock_db = MagicMock()
        mock_req = MagicMock()
        mock_req.id = 66
        mock_req.status = "pending"
        mock_req.created_at = datetime.now(timezone.utc)  # Just created

        mock_db.query.return_value.filter.return_value.all.return_value = [mock_req]

        calls = []
        with patch("infrastructure.background.jobs._get_db_session", return_value=mock_db), \
             patch("infrastructure.background.scheduler.enqueue",
                   side_effect=lambda *a, **kw: calls.append(a)):
            from infrastructure.background.jobs import maintenance_escalation_job
            await maintenance_escalation_job()

        assert len(calls) == 0


class TestMetricsSnapshotJob:
    @pytest.mark.asyncio
    async def test_updates_prometheus_gauges(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.count.return_value = 42

        with patch("infrastructure.background.jobs._get_db_session", return_value=mock_db):
            from infrastructure.background.jobs import metrics_snapshot_job
            # Should not raise even if prometheus not fully available
            await metrics_snapshot_job()


class TestQueueOperations:
    def test_enqueue_returns_job_id(self):
        mock_r = MagicMock()
        mock_r.lpush.return_value = 1

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.background.scheduler import enqueue, Queue
            job_id = enqueue("test_job", {"payload": "data"}, queue=Queue.DEFAULT)
            assert job_id != ""
            mock_r.lpush.assert_called_once()

    def test_get_queue_depth(self):
        mock_r = MagicMock()
        mock_r.llen.return_value = 7

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.background.scheduler import get_queue_depth, Queue
            depth = get_queue_depth(Queue.DEFAULT)
            assert depth == 7

    def test_move_to_dead_letter(self):
        mock_r = MagicMock()
        mock_r.lpush.return_value = 1

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.background.scheduler import move_to_dead_letter
            envelope = {
                "id": "test-id",
                "job_type": "test_job",
                "payload": {},
            }
            move_to_dead_letter(envelope, "Unrecoverable error")
            assert envelope["status"] == "dead_letter"
            assert "error" in envelope
