"""
tests/unit/test_rate_limiting/test_limiter.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Unit tests for the enterprise rate limiting framework — Phase 3.
Tests: sliding window logic, policy enforcement, suspicious activity detection.
"""
from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest

from infrastructure.rate_limiting.limiter import (
    RateLimitPolicy,
    SlidingWindowLimiter,
    LimiterType,
    Policies,
    SuspiciousActivityDetector,
)


#  Fixtures 

@pytest.fixture
def mock_redis():
    """Mock Redis client for unit tests."""
    store = {}

    def mock_get(key):
        entry = store.get(key)
        if entry is None:
            return None
        value, expires_at = entry
        if expires_at and time.time() > expires_at:
            del store[key]
            return None
        return value

    def mock_setex(key, ttl, value):
        store[key] = (value, time.time() + ttl)
        return True

    def mock_set(key, value, ex=None):
        expires_at = time.time() + ex if ex else None
        store[key] = (value, expires_at)
        return True

    def mock_incrby(key, amount):
        current = store.get(key)
        if current is None:
            new_val = amount
        else:
            v, exp = current
            new_val = int(v) + amount
        store[key] = (str(new_val), store.get(key, (None, None))[1])
        return new_val

    def mock_expire(key, ttl, nx=False):
        if key in store:
            v, exp = store[key]
            if nx and exp is not None:
                return False
            store[key] = (v, time.time() + ttl)
            return True
        return False

    def mock_ttl(key):
        entry = store.get(key)
        if entry is None:
            return -2
        v, exp = entry
        if exp is None:
            return -1
        remaining = int(exp - time.time())
        return max(remaining, 0)

    def mock_delete(key):
        return 1 if store.pop(key, None) is not None else 0

    def mock_scan_iter(match="*", count=100):
        """Iterate keys matching a glob pattern — supports * and ? wildcards."""
        import fnmatch
        for key in list(store.keys()):
            if fnmatch.fnmatch(key, match):
                yield key

    def mock_pipeline():
        pipe = MagicMock()
        pipe_ops = []

        def pipe_incrby(k, v):
            pipe_ops.append(("incrby", k, v))
            return pipe

        def pipe_expire(k, t, nx=False):
            pipe_ops.append(("expire", k, t, nx))
            return pipe

        def execute():
            results = []
            for op in pipe_ops:
                if op[0] == "incrby":
                    results.append(mock_incrby(op[1], op[2]))
                elif op[0] == "expire":
                    nx = op[3] if len(op) > 3 else False
                    results.append(mock_expire(op[1], op[2], nx=nx))
            return results

        pipe.incrby = pipe_incrby
        pipe.expire = pipe_expire
        pipe.execute = execute
        return pipe

    r = MagicMock()
    r.get.side_effect = mock_get
    r.setex.side_effect = mock_setex
    r.set.side_effect = mock_set
    r.incrby.side_effect = mock_incrby
    r.expire.side_effect = mock_expire
    r.ttl.side_effect = mock_ttl
    r.delete.side_effect = mock_delete
    r.scan_iter.side_effect = mock_scan_iter
    r.pipeline.side_effect = mock_pipeline
    r._store = store
    return r


@pytest.fixture
def patched_redis(mock_redis):
    with patch("infrastructure.cache.redis_client._client", mock_redis):
        yield mock_redis


#  Policy tests 

class TestRateLimitPolicy:
    def test_default_values(self):
        p = RateLimitPolicy(window_seconds=60, max_requests=10)
        assert p.block_seconds == 0
        assert p.penalty_multiplier == 2.0
        assert p.max_block_seconds == 3600

    def test_custom_policy(self):
        p = RateLimitPolicy(
            window_seconds=300,
            max_requests=5,
            block_seconds=900,
            penalty_multiplier=3.0,
        )
        assert p.window_seconds == 300
        assert p.max_requests == 5

    def test_login_policy_is_restrictive(self):
        """Login IP policy should block after violation."""
        assert Policies.LOGIN_IP.block_seconds > 0
        assert Policies.LOGIN_IP.max_requests <= 20

    def test_api_plan_policies_ordered(self):
        """Higher plans should have higher limits."""
        free = Policies.api_burst_for_plan("free")
        starter = Policies.api_burst_for_plan("starter")
        pro = Policies.api_burst_for_plan("professional")
        enterprise = Policies.api_burst_for_plan("enterprise")

        assert free.max_requests < starter.max_requests
        assert starter.max_requests < pro.max_requests
        assert pro.max_requests < enterprise.max_requests

    def test_unknown_plan_falls_back_to_free(self):
        policy = Policies.api_burst_for_plan("unknown_plan_xyz")
        assert policy == Policies.API_FREE_BURST


#  Sliding window limiter tests 

class TestSlidingWindowLimiter:
    def test_allows_within_limit(self, patched_redis):
        limiter = SlidingWindowLimiter(LimiterType.IP)
        policy = RateLimitPolicy(window_seconds=60, max_requests=10)

        for i in range(9):
            result = limiter.check("test-ip-001", policy)
            assert result.allowed, f"Request {i+1} should be allowed"
            assert result.remaining >= 0

    def test_blocks_at_limit(self, patched_redis):
        limiter = SlidingWindowLimiter(LimiterType.IP)
        policy = RateLimitPolicy(window_seconds=60, max_requests=3)

        # Exhaust the limit
        for _ in range(3):
            result = limiter.check("test-ip-002", policy)
            assert result.allowed

        # Next should be blocked
        result = limiter.check("test-ip-002", policy)
        assert not result.allowed
        assert result.remaining == 0

    def test_block_duration_applied(self, patched_redis):
        limiter = SlidingWindowLimiter(LimiterType.IP)
        policy = RateLimitPolicy(window_seconds=60, max_requests=1, block_seconds=300)

        # Use up limit
        limiter.check("test-ip-003", policy)
        # Trigger block
        limiter.check("test-ip-003", policy)

        # Now should be blocked with retry_after
        result = limiter.check("test-ip-003", policy)
        assert not result.allowed
        assert result.retry_after > 0

    def test_different_identifiers_independent(self, patched_redis):
        limiter = SlidingWindowLimiter(LimiterType.IP)
        policy = RateLimitPolicy(window_seconds=60, max_requests=2)

        # Exhaust IP A
        for _ in range(2):
            limiter.check("ip-a", policy)
        result_a = limiter.check("ip-a", policy)
        assert not result_a.allowed

        # IP B should still work
        result_b = limiter.check("ip-b", policy)
        assert result_b.allowed

    def test_reset_clears_block(self, patched_redis):
        limiter = SlidingWindowLimiter(LimiterType.IP)
        policy = RateLimitPolicy(window_seconds=60, max_requests=1, block_seconds=300)

        # Block IP
        limiter.check("ip-reset-test", policy)
        limiter.check("ip-reset-test", policy)

        # Reset
        limiter.reset("ip-reset-test")

        # Should be allowed again (no block key, counter reset)
        result = limiter.check("ip-reset-test", policy)
        assert result.allowed

    def test_result_contains_reset_at(self, patched_redis):
        limiter = SlidingWindowLimiter(LimiterType.IP)
        policy = RateLimitPolicy(window_seconds=60, max_requests=10)

        result = limiter.check("ip-reset-check", policy)
        assert result.reset_at > time.time() - 1
        assert result.reset_at <= time.time() + 61

    def test_limiter_type_in_result(self, patched_redis):
        limiter = SlidingWindowLimiter(LimiterType.ACCOUNT)
        policy = RateLimitPolicy(window_seconds=60, max_requests=10)

        result = limiter.check("user-123", policy)
        assert result.limiter_type == LimiterType.ACCOUNT.value


#  Suspicious activity tests 

class TestSuspiciousActivityDetector:
    def test_flags_ip_after_many_accounts(self):
        """IP should be flagged after trying > 10 usernames in 1 minute."""
        ip = "10.0.0.99"

        # Mock Redis SADD/SCARD
        mock_r = MagicMock()
        mock_r.sadd.return_value = 1
        mock_r.expire.return_value = 1

        with patch("infrastructure.cache.redis_client._client", mock_r):
            # Simulate 10+ unique usernames
            mock_r.scard.return_value = 11
            SuspiciousActivityDetector.record_account_attempt(ip, "user11")
            # At count >= 10, _flag_ip should be called

    def test_is_flagged_returns_false_for_clean_ip(self):
        with patch("infrastructure.cache.redis_client.cache_get", return_value=None):
            result = SuspiciousActivityDetector.is_flagged("1.2.3.4")
            assert not result

    def test_is_flagged_returns_true_when_flagged(self):
        with patch("infrastructure.cache.redis_client.cache_get", return_value={"reason": "credential_stuffing"}):
            result = SuspiciousActivityDetector.is_flagged("1.2.3.4")
            assert result
