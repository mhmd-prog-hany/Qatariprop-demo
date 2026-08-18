"""
tests/integration/test_observability.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Integration tests for the observability platform — Phase 4.
"""
from __future__ import annotations

from unittest.mock import patch

import pytest


class TestMetrics:
    def test_metrics_counters_increment(self):
        from infrastructure.observability.metrics import (
            HTTP_REQUESTS,
            AUTH_LOGIN_ATTEMPTS,
            CACHE_HITS,
            CACHE_MISSES,
        )
        # These are either real Prometheus metrics or noop — both should work
        HTTP_REQUESTS.labels(method="GET", endpoint="/test", status="200").inc()
        AUTH_LOGIN_ATTEMPTS.labels(method="web", result="success").inc()
        CACHE_HITS.inc()
        CACHE_MISSES.inc()

    def test_generate_metrics_returns_bytes(self):
        from infrastructure.observability.metrics import generate_metrics
        data, content_type = generate_metrics()
        assert isinstance(data, bytes)
        assert len(content_type) > 0

    def test_timed_db_query_context_manager(self):
        from infrastructure.observability.metrics import timed_db_query
        with timed_db_query("select") as ctx:
            # Simulate a query
            result = 1 + 1
        assert result == 2  # Context manager shouldn't interfere

    def test_timed_db_query_records_error(self):
        from infrastructure.observability.metrics import timed_db_query
        with pytest.raises(ValueError):
            with timed_db_query("select"):
                raise ValueError("DB error simulation")


class TestSentryIntegration:
    def test_init_without_dsn_returns_false(self):
        with patch.dict("os.environ", {"SENTRY_DSN": ""}):
            from infrastructure.observability.sentry import init_sentry
            result = init_sentry()
            assert result is False

    def test_capture_exception_when_sentry_unavailable(self):
        """Should not raise when sentry-sdk is not installed."""
        with patch("infrastructure.observability.sentry._SENTRY_AVAILABLE", False):
            from infrastructure.observability.sentry import capture_exception
            result = capture_exception(ValueError("test error"))
            assert result is None

    def test_capture_job_failure(self):
        with patch("infrastructure.observability.sentry._SENTRY_AVAILABLE", False):
            from infrastructure.observability.sentry import capture_job_failure
            result = capture_job_failure(
                "rent_reminder",
                RuntimeError("DB connection lost"),
                context={"owner_id": 5},
            )
            assert result is None

    def test_set_user_context_graceful(self):
        with patch("infrastructure.observability.sentry._SENTRY_AVAILABLE", False):
            from infrastructure.observability.sentry import set_user_context
            # Should not raise
            set_user_context(1, "testuser", "admin")

    def test_before_send_strips_password(self):
        from infrastructure.observability.sentry import _before_send
        event = {
            "request": {
                "data": {
                    "username": "alice",
                    "password": "super_secret_123",
                }
            }
        }
        result = _before_send(event, {})
        assert result["request"]["data"]["password"] == "[REDACTED]"
        assert result["request"]["data"]["username"] == "alice"

    def test_before_send_strips_token(self):
        from infrastructure.observability.sentry import _before_send
        event = {"request": {"data": {"token": "bearer_abc123"}}}
        result = _before_send(event, {})
        assert result["request"]["data"]["token"] == "[REDACTED]"


class TestMonitoringRouter:
    def test_health_detailed_endpoint_structure(self):
        """health/detailed endpoint should return structured response."""
        import asyncio

        # Test the response structure by calling the function directly
        async def run():
            from presentation.web.routers.monitoring import health_detailed
            with patch("infrastructure.cache.redis_client.ping", return_value=True), \
                 patch("infrastructure.background.scheduler.scheduler") as mock_sched:
                mock_sched.running = True
                mock_sched.get_jobs.return_value = []
                response = await health_detailed()
                return response

        response = asyncio.get_event_loop().run_until_complete(run())
        # Response should be a JSONResponse
        import json
        data = json.loads(response.body)
        assert "status" in data
        assert "components" in data
        assert "redis" in data["components"]
