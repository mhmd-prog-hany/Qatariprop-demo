"""
tests/unit/phase7/test_redis_cluster.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 7 — Redis cluster, tenant isolation, distributed lock tests.
"""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock, patch


class TestRedisClusterModule:
    def test_import_redis_cluster_module(self):
        from infrastructure.cache.redis_cluster import (
            tenant_ns, global_ns, redis_health_check,
            TenantSessionStore, tenant_distributed_lock,
        )
        assert tenant_ns is not None

    def test_tenant_ns_includes_owner_id(self):
        from infrastructure.cache.redis_cluster import tenant_ns
        key = tenant_ns(42, "sessions", "abc123")
        assert "t42" in key
        assert "sessions" in key
        assert "abc123" in key

    def test_tenant_ns_different_owners_produce_different_keys(self):
        from infrastructure.cache.redis_cluster import tenant_ns
        k1 = tenant_ns(1, "test", "key")
        k2 = tenant_ns(2, "test", "key")
        assert k1 != k2

    def test_global_ns_no_owner_scope(self):
        from infrastructure.cache.redis_cluster import global_ns
        key = global_ns("health", "probe")
        assert "health" in key
        assert "probe" in key

    def test_global_ns_does_not_include_owner(self):
        from infrastructure.cache.redis_cluster import global_ns
        key = global_ns("system", "lock")
        assert ":t" not in key  # no tenant prefix


class TestTenantSessionStore:
    @patch("infrastructure.cache.redis_cluster.get_cluster_client")
    def test_session_key_includes_owner_and_session_id(self, mock_client):
        from infrastructure.cache.redis_cluster import TenantSessionStore
        key = TenantSessionStore.session_key(owner_id=5, session_id="sess_abc")
        assert "t5" in key
        assert "sess_abc" in key

    @patch("infrastructure.cache.redis_cluster.get_cluster_client")
    def test_set_session_calls_redis_setex(self, mock_client):
        mock_redis = MagicMock()
        mock_redis.setex.return_value = True
        mock_client.return_value = mock_redis

        from infrastructure.cache.redis_cluster import TenantSessionStore
        result = TenantSessionStore.set(owner_id=1, session_id="s1", data={"user_id": 1})
        assert result is True
        mock_redis.setex.assert_called_once()

    @patch("infrastructure.cache.redis_cluster.get_cluster_client")
    def test_revoke_session_sets_revoke_key(self, mock_client):
        mock_redis = MagicMock()
        mock_redis.setex.return_value = True
        mock_client.return_value = mock_redis

        from infrastructure.cache.redis_cluster import TenantSessionStore
        result = TenantSessionStore.revoke(owner_id=1, session_id="sess_x")
        assert result is True
        mock_redis.setex.assert_called_once()

    @patch("infrastructure.cache.redis_cluster.get_cluster_client")
    def test_is_revoked_returns_false_when_key_absent(self, mock_client):
        mock_redis = MagicMock()
        mock_redis.exists.return_value = 0
        mock_client.return_value = mock_redis

        from infrastructure.cache.redis_cluster import TenantSessionStore
        assert TenantSessionStore.is_revoked(owner_id=1, session_id="sess_y") is False

    @patch("infrastructure.cache.redis_cluster.get_cluster_client")
    def test_is_revoked_returns_true_when_key_present(self, mock_client):
        mock_redis = MagicMock()
        mock_redis.exists.return_value = 1
        mock_client.return_value = mock_redis

        from infrastructure.cache.redis_cluster import TenantSessionStore
        assert TenantSessionStore.is_revoked(owner_id=1, session_id="sess_z") is True


class TestStatelessValidator:
    def test_get_instance_id_returns_string(self):
        from infrastructure.scaling.stateless_validator import get_instance_id
        instance_id = get_instance_id()
        assert isinstance(instance_id, str)
        assert len(instance_id) > 0

    def test_stateless_result_has_required_fields(self):
        from infrastructure.scaling.stateless_validator import StatelessValidationResult
        result = StatelessValidationResult(
            instance_id="test-123",
            hostname="myhost",
            pid=1234,
            redis_connected=True,
            redis_latency_ms=1.5,
            session_backend="redis",
            local_state_risk="none",
            scaling_ready=True,
        )
        d = result.to_dict()
        assert "instance_id" in d
        assert "redis_connected" in d
        assert "scaling_ready" in d

    @patch("infrastructure.cache.redis_cluster.redis_health_check")
    def test_validate_stateless_redis_connected(self, mock_health):
        mock_health.return_value = {
            "status": "healthy", "latency_ms": 1.0,
            "connected_nodes": 1, "mode": "standalone", "error": None,
        }
        from infrastructure.scaling.stateless_validator import validate_stateless_runtime
        result = validate_stateless_runtime()
        assert result.redis_connected is True

    @patch("infrastructure.cache.redis_cluster.redis_health_check")
    def test_validate_stateless_redis_unreachable(self, mock_health):
        mock_health.side_effect = Exception("Connection refused")
        from infrastructure.scaling.stateless_validator import validate_stateless_runtime
        result = validate_stateless_runtime()
        assert result.redis_connected is False
        assert result.scaling_ready is False
        assert result.local_state_risk == "high"


class TestTenantIsolationValidator:
    @patch("infrastructure.cache.redis_cluster.tenant_cache_set")
    @patch("infrastructure.cache.redis_cluster.tenant_cache_get")
    @patch("infrastructure.cache.redis_cluster.tenant_cache_delete")
    def test_isolation_verified_when_cross_read_returns_none(
        self, mock_del, mock_get, mock_set
    ):
        mock_set.return_value = True
        mock_del.return_value = True
        # Same owner returns value, other owner returns None
        def get_side_effect(owner_id, key):
            if owner_id < 10000:
                return "isolation_probe"
            return None
        mock_get.side_effect = get_side_effect

        from infrastructure.scaling.stateless_validator import validate_tenant_isolation
        result = validate_tenant_isolation(owner_id=1)
        assert result["isolation_verified"] is True

    @patch("infrastructure.cache.redis_cluster.tenant_cache_set")
    @patch("infrastructure.cache.redis_cluster.tenant_cache_get")
    @patch("infrastructure.cache.redis_cluster.tenant_cache_delete")
    def test_isolation_violation_detected(self, mock_del, mock_get, mock_set):
        mock_set.return_value = True
        mock_del.return_value = True
        # Both owners return the same value (LEAK!)
        mock_get.return_value = "isolation_probe"

        from infrastructure.scaling.stateless_validator import validate_tenant_isolation
        result = validate_tenant_isolation(owner_id=1)
        assert result["isolation_verified"] is False
        assert result["error"] is not None
