"""
tests/integration/test_rate_limiting_integration.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Integration tests for rate limiting on auth endpoints — Phase 3.
Uses FastAPI TestClient; mocks Redis for isolation.
"""
from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def mock_redis_store():
    """In-memory Redis mock for integration tests."""
    store = {}
    sets = {}

    mock = MagicMock()

    def get(key):
        v = store.get(key)
        if v is None:
            return None
        val, exp = v
        import time
        if exp and time.time() > exp:
            del store[key]
            return None
        return val

    def setex(key, ttl, value):
        import time
        store[key] = (value, time.time() + ttl)
        return True

    def set_(key, value, ex=None):
        import time
        exp = time.time() + ex if ex else None
        store[key] = (value, exp)
        return True

    def incrby(key, amount):
        val = store.get(key)
        current = 0 if val is None else int(val[0])
        new_val = current + amount
        store[key] = (str(new_val), store.get(key, (None, None))[1] if val else None)
        return new_val

    def expire(key, ttl, nx=False):
        import time
        if key not in store:
            return False
        v, exp = store[key]
        if nx and exp is not None:
            return False
        store[key] = (v, time.time() + ttl)
        return True

    def ttl(key):
        import time
        val = store.get(key)
        if val is None:
            return -2
        _, exp = val
        if exp is None:
            return -1
        return max(0, int(exp - time.time()))

    def delete(*keys):
        count = sum(1 for k in keys if store.pop(k, None) is not None)
        return count

    def scan_iter(match=None, count=None):
        import fnmatch
        for key in list(store.keys()):
            if match is None or fnmatch.fnmatch(key, match):
                yield key

    def sadd(key, *values):
        if key not in sets:
            sets[key] = set()
        old_len = len(sets[key])
        sets[key].update(values)
        return len(sets[key]) - old_len

    def scard(key):
        return len(sets.get(key, set()))

    def pipeline():
        pipe = MagicMock()
        ops = []
        pipe.incrby = lambda k, v: ops.append(("incrby", k, v)) or pipe
        pipe.expire = lambda k, t, nx=False: ops.append(("expire", k, t, nx)) or pipe

        def execute():
            results = []
            for op in ops:
                if op[0] == "incrby":
                    results.append(incrby(op[1], op[2]))
                elif op[0] == "expire":
                    nx = op[3] if len(op) > 3 else False
                    results.append(expire(op[1], op[2], nx=nx))
            return results

        pipe.execute = execute
        return pipe

    def ping():
        return True

    mock.get.side_effect = get
    mock.setex.side_effect = setex
    mock.set.side_effect = set_
    mock.incrby.side_effect = incrby
    mock.expire.side_effect = expire
    mock.ttl.side_effect = ttl
    mock.delete.side_effect = delete
    mock.scan_iter.side_effect = scan_iter
    mock.sadd.side_effect = sadd
    mock.scard.side_effect = scard
    mock.pipeline.side_effect = pipeline
    mock.ping.side_effect = ping
    mock._store = store
    return mock


class TestLoginRateLimiting:
    """Test that login endpoints are protected by rate limiting."""

    def test_login_blocked_after_too_many_ip_attempts(self, mock_redis_store):
        """
        Simulate > 20 login attempts from same IP → expect 429 on the 21st.
        """
        from infrastructure.rate_limiting.limiter import IP_LIMITER, Policies, SlidingWindowLimiter, LimiterType

        with patch("infrastructure.cache.redis_client._client", mock_redis_store):
            limiter = SlidingWindowLimiter(LimiterType.IP)
            policy = Policies.LOGIN_IP

            # Exhaust 20 allowed attempts
            for i in range(20):
                result = limiter.check("login:192.168.1.1", policy)
                assert result.allowed, f"Attempt {i+1} should be allowed"

            # 21st should be blocked
            result = limiter.check("login:192.168.1.1", policy)
            assert not result.allowed
            assert result.retry_after > 0

    def test_account_lockout_after_5_failures(self, mock_redis_store):
        """Account should lock after 5 failed login attempts."""
        from infrastructure.rate_limiting.limiter import ACCOUNT_LIMITER, Policies

        with patch("infrastructure.cache.redis_client._client", mock_redis_store):
            policy = Policies.LOGIN_ACCOUNT

            for i in range(5):
                result = ACCOUNT_LIMITER.check("login:testuser", policy)
                assert result.allowed, f"Attempt {i+1} should be allowed"

            # 6th attempt should be blocked
            result = ACCOUNT_LIMITER.check("login:testuser", policy)
            assert not result.allowed

    def test_different_users_not_affected_by_each_other(self, mock_redis_store):
        """Locking user A should not affect user B."""
        from infrastructure.rate_limiting.limiter import ACCOUNT_LIMITER, Policies

        with patch("infrastructure.cache.redis_client._client", mock_redis_store):
            policy = Policies.LOGIN_ACCOUNT

            # Lock user A
            for _ in range(6):
                ACCOUNT_LIMITER.check("login:user_a", policy)

            # User B should still be allowed
            result = ACCOUNT_LIMITER.check("login:user_b", policy)
            assert result.allowed

    def test_rate_limit_result_has_headers_info(self, mock_redis_store):
        """Result object should contain data needed for HTTP headers."""
        from infrastructure.rate_limiting.limiter import IP_LIMITER, Policies

        with patch("infrastructure.cache.redis_client._client", mock_redis_store):
            result = IP_LIMITER.check("login:10.0.0.1", Policies.LOGIN_IP)
            assert result.allowed
            assert hasattr(result, "remaining")
            assert hasattr(result, "reset_at")
            assert hasattr(result, "limiter_type")


class TestPasswordResetRateLimiting:
    def test_reset_blocked_after_5_per_hour(self, mock_redis_store):
        """Password reset endpoint allows 5 requests/hour per IP."""
        from infrastructure.rate_limiting.limiter import IP_LIMITER, Policies

        with patch("infrastructure.cache.redis_client._client", mock_redis_store):
            policy = Policies.RESET_IP
            ip = "reset-ip-test"

            for i in range(5):
                result = IP_LIMITER.check(f"reset:{ip}", policy)
                assert result.allowed

            result = IP_LIMITER.check(f"reset:{ip}", policy)
            assert not result.allowed


class TestAPIRateLimitsByPlan:
    """Test that different API plans have correct rate limits."""

    def test_free_plan_burst_limit(self, mock_redis_store):
        from infrastructure.rate_limiting.limiter import ENDPOINT_LIMITER, Policies

        with patch("infrastructure.cache.redis_client._client", mock_redis_store):
            policy = Policies.API_FREE_BURST
            identifier = "api:burst:user-free-1"

            for i in range(policy.max_requests):
                result = ENDPOINT_LIMITER.check(identifier, policy)
                assert result.allowed

            result = ENDPOINT_LIMITER.check(identifier, policy)
            assert not result.allowed

    def test_enterprise_has_more_capacity_than_free(self):
        from infrastructure.rate_limiting.limiter import Policies
        free = Policies.API_FREE_BURST
        enterprise = Policies.API_ENTERPRISE_BURST
        assert enterprise.max_requests > free.max_requests * 5


class TestAdminUnlock:
    def test_unlock_ip_resets_limits(self, mock_redis_store):
        from infrastructure.rate_limiting.limiter import IP_LIMITER, Policies
        from infrastructure.rate_limiting.dependencies import unlock_ip

        with patch("infrastructure.cache.redis_client._client", mock_redis_store):
            # Block IP
            policy = Policies.LOGIN_IP
            for _ in range(21):
                IP_LIMITER.check("login:blocked-ip", policy)

            # Admin unlock
            unlock_ip("blocked-ip")

            # Should be allowed again
            result = IP_LIMITER.check("login:blocked-ip", policy)
            assert result.allowed
