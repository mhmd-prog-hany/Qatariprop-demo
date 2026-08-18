"""
tests/unit/test_cache/test_cache_manager.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for the Redis cache platform layer — Phase 6.
"""
from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest


#  Cache helpers 

class TestCacheHelpers:
    def test_cache_set_and_get(self):
        mock_r = MagicMock()
        mock_r.setex.return_value = True
        mock_r.get.return_value = json.dumps({"key": "value"})

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.cache.redis_client import cache_set, cache_get
            assert cache_set("test:key", {"key": "value"}, ttl=60)
            result = cache_get("test:key")
            assert result == {"key": "value"}

    def test_cache_get_miss_returns_none(self):
        mock_r = MagicMock()
        mock_r.get.return_value = None

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.cache.redis_client import cache_get
            assert cache_get("nonexistent:key") is None

    def test_cache_get_graceful_on_redis_error(self):
        from redis.exceptions import ConnectionError as RedisConnError
        mock_r = MagicMock()
        mock_r.get.side_effect = RedisConnError("connection refused")

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.cache.redis_client import cache_get
            result = cache_get("any:key")
            assert result is None  # Graceful degradation

    def test_cache_delete(self):
        mock_r = MagicMock()
        mock_r.delete.return_value = 1

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.cache.redis_client import cache_delete
            assert cache_delete("test:key")

    def test_cache_increment(self):
        mock_r = MagicMock()
        pipe = MagicMock()
        pipe.execute.return_value = [5, True]
        mock_r.pipeline.return_value = pipe

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.cache.redis_client import cache_increment
            result = cache_increment("counter:key", 1, ttl=300)
            assert result == 5

    def test_namespace_helper(self):
        from infrastructure.cache.redis_client import ns
        key = ns("query", "123", "properties")
        assert key == "qp:query:123:properties"
        assert key.startswith("qp:")

    def test_cache_set_handles_non_serializable(self):
        """cache_set should not raise on complex types — uses default=str."""
        from datetime import datetime
        mock_r = MagicMock()
        mock_r.setex.return_value = True

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.cache.redis_client import cache_set
            result = cache_set("dt:key", {"dt": datetime.now()}, ttl=60)
            assert result is True


#  Domain caches 

class TestQueryCache:
    def test_key_format(self):
        from infrastructure.cache.cache_manager import QueryCache
        key = QueryCache.key(owner_id=42, query_sig="properties_list")
        assert "42" in key
        assert "properties_list" in key
        assert key.startswith("qp:")

    def test_get_returns_none_on_miss(self):
        with patch("infrastructure.cache.redis_client.cache_get", return_value=None):
            from infrastructure.cache.cache_manager import QueryCache
            result = QueryCache.get(1, "test_query")
            assert result is None

    def test_set_and_get(self):
        data = [{"id": 1, "name": "Test"}]
        with patch("infrastructure.cache.redis_client.cache_set", return_value=True), \
             patch("infrastructure.cache.redis_client.cache_get", return_value=data):
            from infrastructure.cache.cache_manager import QueryCache
            assert QueryCache.set(1, "test_query", data)
            assert QueryCache.get(1, "test_query") == data


class TestDashboardCache:
    def test_ttl_is_short(self):
        from infrastructure.cache.cache_manager import DASHBOARD_CACHE_TTL
        # Dashboard should refresh every 2 min max
        assert DASHBOARD_CACHE_TTL <= 120

    def test_invalidate_owner(self):
        deleted = 3
        with patch("infrastructure.cache.redis_client.cache_delete_pattern", return_value=deleted):
            from infrastructure.cache.cache_manager import DashboardCache
            count = DashboardCache.invalidate(owner_id=5)
            assert count == deleted


class TestSessionStore:
    def test_revoke_and_check(self):
        session_id = "abc123"

        with patch("infrastructure.cache.redis_client.cache_set", return_value=True), \
             patch("infrastructure.cache.redis_client.cache_get", return_value=True):
            from infrastructure.cache.cache_manager import SessionStore
            SessionStore.revoke(session_id)
            assert SessionStore.is_revoked(session_id)

    def test_not_revoked_by_default(self):
        with patch("infrastructure.cache.redis_client.cache_get", return_value=None):
            from infrastructure.cache.cache_manager import SessionStore
            assert not SessionStore.is_revoked("new-session-id")


#  Distributed lock 

class TestDistributedLock:
    def test_lock_acquired_and_released(self):
        mock_lock = MagicMock()
        mock_lock.acquire.return_value = True
        mock_lock.release.return_value = None

        mock_r = MagicMock()
        mock_r.lock.return_value = mock_lock

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.cache.redis_client import distributed_lock
            with distributed_lock("test-resource") as acquired:
                assert acquired
            mock_lock.release.assert_called_once()

    def test_lock_not_acquired_yields_false(self):
        mock_lock = MagicMock()
        mock_lock.acquire.return_value = False

        mock_r = MagicMock()
        mock_r.lock.return_value = mock_lock

        with patch("infrastructure.cache.redis_client._client", mock_r):
            from infrastructure.cache.redis_client import distributed_lock
            with distributed_lock("test-resource", blocking=False) as acquired:
                assert not acquired
