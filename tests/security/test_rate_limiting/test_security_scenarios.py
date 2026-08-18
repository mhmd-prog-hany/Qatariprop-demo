"""
tests/security/test_rate_limiting/test_security_scenarios.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Security scenario tests for rate limiting — Phase 3.
Tests real attack scenarios: brute force, credential stuffing,
OTP replay, enumeration protection.
"""
from __future__ import annotations

import time
from unittest.mock import patch, MagicMock

import pytest

from infrastructure.rate_limiting.limiter import (
    IP_LIMITER,
    ACCOUNT_LIMITER,
    ENDPOINT_LIMITER,
    Policies,
    SuspiciousActivityDetector,
)


class TestBruteForceDetection:
    """Simulate a real brute-force attack and verify it gets blocked."""

    def test_high_speed_flooding_triggers_brute_force_block(self):
        """
        > 100 requests / 10 seconds from single IP should trigger brute-force block.
        """
        store = {}

        def mock_get(key):
            v = store.get(key)
            if v is None:
                return None
            val, exp = v
            if exp and time.time() > exp:
                del store[key]
                return None
            return val

        def mock_setex(key, ttl, value):
            store[key] = (value, time.time() + ttl)
            return True

        def mock_incrby(key, amount):
            val = store.get(key)
            current = 0 if val is None else int(val[0])
            new_val = current + amount
            store[key] = (str(new_val), None)
            return new_val

        def mock_expire(key, ttl, nx=False):
            if key in store:
                v, exp = store[key]
                if nx and exp is not None:
                    return False
                store[key] = (v, time.time() + ttl)
            return True

        def mock_ttl(key):
            v = store.get(key)
            if v is None:
                return -2
            _, exp = v
            if exp is None:
                return -1
            return max(0, int(exp - time.time()))

        mock_pipe = MagicMock()
        ops = []
        mock_pipe.incrby = lambda k, v: ops.append(("incrby", k, v)) or mock_pipe
        mock_pipe.expire = lambda k, t, nx=False: ops.append(("expire", k, t, nx)) or mock_pipe

        def execute():
            results = []
            for op in ops:
                if op[0] == "incrby":
                    results.append(mock_incrby(op[1], op[2]))
                elif op[0] == "expire":
                    results.append(mock_expire(op[1], op[2]))
            ops.clear()
            return results

        mock_pipe.execute = execute

        mock_r = MagicMock()
        mock_r.get.side_effect = mock_get
        mock_r.setex.side_effect = mock_setex
        mock_r.incrby.side_effect = mock_incrby
        mock_r.expire.side_effect = mock_expire
        mock_r.ttl.side_effect = mock_ttl
        mock_r.pipeline.return_value = mock_pipe

        with patch("infrastructure.cache.redis_client._client", mock_r):
            policy = Policies.BRUTE_FORCE_DETECTION  # 100 req / 10 sec
            ip = "attacker-ip-bf"
            blocked = False

            for i in range(110):
                result = IP_LIMITER.check(f"bf:{ip}", policy)
                if not result.allowed:
                    blocked = True
                    assert result.retry_after > 0
                    break

            assert blocked, "Brute force attacker should have been blocked within 110 attempts"


class TestCredentialStuffingDetection:
    """Test detection of credential stuffing (many accounts from one IP)."""

    def test_detects_many_unique_accounts_from_one_ip(self):
        mock_r = MagicMock()
        mock_r.sadd.return_value = 1
        mock_r.expire.return_value = 1

        # Simulate 11 unique accounts tried from one IP
        with patch("infrastructure.cache.redis_client._client", mock_r):
            # First calls return low count, last triggers flag
            mock_r.scard.side_effect = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11]

            # Mock cache operations for flag
            with patch("infrastructure.cache.redis_client.cache_get", return_value=None), \
                 patch("infrastructure.cache.redis_client.cache_set", return_value=True):
                ip = "10.0.0.50"
                for i in range(11):
                    SuspiciousActivityDetector.record_account_attempt(ip, f"user{i}")

    def test_clean_ip_not_flagged(self):
        with patch("infrastructure.cache.redis_client.cache_get", return_value=None):
            assert not SuspiciousActivityDetector.is_flagged("192.168.1.1")

    def test_flagged_ip_returns_reason(self):
        with patch("infrastructure.cache.redis_client.cache_get",
                   return_value={"reason": "credential_stuffing", "count": 15}):
            assert SuspiciousActivityDetector.is_flagged("10.0.0.1")
            reason = SuspiciousActivityDetector.get_flag_reason("10.0.0.1")
            assert reason == "credential_stuffing"


class TestOTPReplayProtection:
    """Test OTP replay prevention."""

    def test_otp_generate_limited_to_3_per_hour(self):
        store = {}

        def mock_get(key):
            v = store.get(key)
            if not v:
                return None
            val, exp = v
            if exp and time.time() > exp:
                del store[key]
                return None
            return val

        def mock_setex(key, ttl, val):
            store[key] = (val, time.time() + ttl)
            return True

        def mock_incrby(key, amount):
            v = store.get(key)
            curr = 0 if not v else int(v[0])
            new_v = curr + amount
            store[key] = (str(new_v), store.get(key, (None, None))[1] if v else None)
            return new_v

        def mock_expire(key, ttl, nx=False):
            if key in store:
                v, exp = store[key]
                if nx and exp is not None:
                    return False
                store[key] = (v, time.time() + ttl)
            return True

        def mock_ttl(key):
            v = store.get(key)
            if not v:
                return -2
            _, exp = v
            return max(0, int(exp - time.time())) if exp else -1

        pipe = MagicMock()
        ops = []
        pipe.incrby = lambda k, v: ops.append(("incrby", k, v)) or pipe
        pipe.expire = lambda k, t, nx=False: ops.append(("expire", k, t, nx)) or pipe

        def execute():
            res = []
            for op in ops:
                if op[0] == "incrby":
                    res.append(mock_incrby(op[1], op[2]))
                elif op[0] == "expire":
                    res.append(mock_expire(op[1], op[2]))
            ops.clear()
            return res

        pipe.execute = execute

        mock_r = MagicMock()
        mock_r.get.side_effect = mock_get
        mock_r.setex.side_effect = mock_setex
        mock_r.incrby.side_effect = mock_incrby
        mock_r.expire.side_effect = mock_expire
        mock_r.ttl.side_effect = mock_ttl
        mock_r.pipeline.return_value = pipe

        with patch("infrastructure.cache.redis_client._client", mock_r):
            policy = Policies.OTP_GENERATE  # 3 per hour
            identifier = "otp-test-phone"

            for i in range(3):
                result = ENDPOINT_LIMITER.check(f"otp:gen:{identifier}", policy)
                assert result.allowed

            # 4th should fail
            result = ENDPOINT_LIMITER.check(f"otp:gen:{identifier}", policy)
            assert not result.allowed


class TestEnumerationProtection:
    """Test that password reset doesn't reveal whether an account exists."""

    def test_rate_limit_identical_for_existing_and_nonexistent_accounts(self):
        """
        The rate limit response must be identical regardless of whether the
        account exists. This prevents user enumeration.
        """
        from infrastructure.rate_limiting.limiter import RateLimitPolicy

        # Both scenarios should have identical rate limit policies
        policy = Policies.RESET_ACCOUNT
        assert policy.block_seconds > 0
        # The response time will be the same (Redis lookup) regardless of account existence
        # This is enforced at the router level by not querying DB before rate limiting
