"""
infrastructure/rate_limiting/limiter.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Rate Limiting Framework — QatariProp Phase 3.
ADDITIVE — does NOT modify any existing auth, routes, or middleware.

Architecture: Multi-layer, Redis-backed sliding window rate limiting.

Layers:
  1. IP-based    — Protects against single-source flooding
  2. Account-based — Protects against credential stuffing
  3. Endpoint-based — Per-route burst and sustained limits
  4. Tenant-based — SaaS plan quota enforcement

Each layer uses Redis sliding window counters with exponential backoff
for repeated violations.

All events are:
  - Logged to structured logger
  - Emitted as Prometheus metrics
  - Available for audit trail (Phase 3 audit hooks)
"""
from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from enum import Enum
from typing import Optional

from infrastructure.cache.redis_client import cache_increment, cache_get, cache_set, cache_ttl, ns

logger = logging.getLogger(__name__)


#  Rate limit policy definition 

@dataclass
class RateLimitPolicy:
    """
    Defines a rate limit rule.

    window_seconds: rolling window duration
    max_requests:   maximum requests allowed in the window
    block_seconds:  how long to block after violation (0 = no block, just reject)
    penalty_multiplier: multiply block_seconds on repeat violations (exponential backoff)
    max_block_seconds: cap on penalty duration
    """
    window_seconds: int
    max_requests: int
    block_seconds: int = 0
    penalty_multiplier: float = 2.0
    max_block_seconds: int = 3600  # 1 hour cap


@dataclass
class RateLimitResult:
    allowed: bool
    remaining: int
    reset_at: int          # Unix timestamp when window resets
    retry_after: int = 0   # seconds until request can be retried (if blocked)
    reason: str = ""       # human-readable block reason
    limiter_type: str = "" # ip|account|endpoint|tenant


class LimiterType(str, Enum):
    IP       = "ip"
    ACCOUNT  = "account"
    ENDPOINT = "endpoint"
    TENANT   = "tenant"


#  Core sliding window limiter 

class SlidingWindowLimiter:
    """
    Redis-backed sliding window rate limiter.
    Uses two counters (current window + previous window) to approximate
    a smooth sliding window without sorted sets.
    """

    def __init__(self, limiter_type: LimiterType):
        self.limiter_type = limiter_type

    def _window_key(self, identifier: str, policy: RateLimitPolicy) -> str:
        now = int(time.time())
        window = now // policy.window_seconds
        return ns("rl", self.limiter_type.value, identifier, str(window))

    def _prev_window_key(self, identifier: str, policy: RateLimitPolicy) -> str:
        now = int(time.time())
        window = (now // policy.window_seconds) - 1
        return ns("rl", self.limiter_type.value, identifier, str(window))

    def _block_key(self, identifier: str) -> str:
        return ns("rl", "blocked", self.limiter_type.value, identifier)

    def _violation_key(self, identifier: str) -> str:
        return ns("rl", "violations", self.limiter_type.value, identifier)

    def check(self, identifier: str, policy: RateLimitPolicy) -> RateLimitResult:
        """Check and increment rate limit counter. Returns result with allowed flag."""
        # 1. Check if currently blocked (previous penalty)
        block_data = cache_get(self._block_key(identifier))
        if block_data:
            retry_after = cache_ttl(self._block_key(identifier))
            self._emit_metric(identifier, "blocked")
            return RateLimitResult(
                allowed=False,
                remaining=0,
                reset_at=int(time.time()) + max(retry_after, 0),
                retry_after=max(retry_after, 0),
                reason=f"Blocked: {block_data.get('reason', 'rate_limit_violation')}",
                limiter_type=self.limiter_type.value,
            )

        # 2. Sliding window calculation
        now = int(time.time())
        window_start = (now // policy.window_seconds) * policy.window_seconds
        window_elapsed = now - window_start
        window_fraction = window_elapsed / policy.window_seconds

        curr_key = self._window_key(identifier, policy)
        prev_key = self._prev_window_key(identifier, policy)

        curr_count = int(cache_get(curr_key) or 0)
        prev_count = int(cache_get(prev_key) or 0)

        # Weighted previous window count
        effective_count = int(prev_count * (1 - window_fraction) + curr_count)

        if effective_count >= policy.max_requests:
            # Violation — apply penalty
            violations = int(cache_get(self._violation_key(identifier)) or 0) + 1
            cache_set(self._violation_key(identifier), violations, 86400)

            if policy.block_seconds > 0:
                block_duration = min(
                    int(policy.block_seconds * (policy.penalty_multiplier ** (violations - 1))),
                    policy.max_block_seconds,
                )
                cache_set(
                    self._block_key(identifier),
                    {"reason": "rate_limit_violation", "violations": violations},
                    block_duration,
                )
                retry_after = block_duration
            else:
                retry_after = policy.window_seconds - window_elapsed

            self._emit_metric(identifier, "rejected")
            logger.warning(
                "[RateLimit] %s BLOCKED identifier=%s violations=%d retry_after=%ds",
                self.limiter_type.value, self._safe_identifier(identifier), violations, retry_after,
            )
            return RateLimitResult(
                allowed=False,
                remaining=0,
                reset_at=window_start + policy.window_seconds,
                retry_after=retry_after,
                reason="Rate limit exceeded",
                limiter_type=self.limiter_type.value,
            )

        # 3. Increment current window counter
        new_count = cache_increment(curr_key, 1, ttl=policy.window_seconds * 2)

        remaining = max(0, policy.max_requests - new_count)
        self._emit_metric(identifier, "allowed")

        return RateLimitResult(
            allowed=True,
            remaining=remaining,
            reset_at=window_start + policy.window_seconds,
            limiter_type=self.limiter_type.value,
        )

    def reset(self, identifier: str) -> None:
        """Manually reset limits for an identifier (admin action)."""
        from infrastructure.cache.redis_client import cache_delete, cache_delete_pattern
        # Window counters use a glob pattern (multiple time-window keys)
        cache_delete_pattern(ns("rl", self.limiter_type.value, identifier, "*"))
        # Block and violation keys are exact keys — use cache_delete, not pattern scan
        cache_delete(ns("rl", "blocked", self.limiter_type.value, identifier))
        cache_delete(ns("rl", "violations", self.limiter_type.value, identifier))

    def _safe_identifier(self, identifier: str) -> str:
        """Hash identifier to avoid leaking IPs/usernames in logs."""
        return hashlib.sha256(identifier.encode()).hexdigest()[:12]

    def _emit_metric(self, identifier: str, result: str) -> None:
        try:
            from infrastructure.observability.metrics import RATE_LIMIT_HITS, RATE_LIMIT_BLOCKED
            if result in ("blocked", "rejected"):
                RATE_LIMIT_BLOCKED.labels(reason=self.limiter_type.value).inc()
            RATE_LIMIT_HITS.labels(
                limiter=self.limiter_type.value,
                endpoint="general",
            ).inc()
        except Exception:
            pass


#  Pre-configured limiters 

IP_LIMITER      = SlidingWindowLimiter(LimiterType.IP)
ACCOUNT_LIMITER = SlidingWindowLimiter(LimiterType.ACCOUNT)
ENDPOINT_LIMITER = SlidingWindowLimiter(LimiterType.ENDPOINT)
TENANT_LIMITER  = SlidingWindowLimiter(LimiterType.TENANT)


#  Named policies 

class Policies:
    """All rate limiting policies in one place. Configurable via environment."""

    import os as _os

    #  Login protection 
    # IP: 20 attempts / 5 min → 15 min block (doubles per repeat)
    LOGIN_IP = RateLimitPolicy(
        window_seconds=300,
        max_requests=20,
        block_seconds=900,
        penalty_multiplier=2.0,
        max_block_seconds=86400,
    )

    # Account: 5 attempts / 5 min → 15 min block
    LOGIN_ACCOUNT = RateLimitPolicy(
        window_seconds=300,
        max_requests=5,
        block_seconds=900,
        penalty_multiplier=2.0,
        max_block_seconds=86400,
    )

    #  Password reset protection 
    RESET_IP = RateLimitPolicy(
        window_seconds=3600,
        max_requests=5,
        block_seconds=3600,
    )

    RESET_ACCOUNT = RateLimitPolicy(
        window_seconds=3600,
        max_requests=3,
        block_seconds=7200,
    )

    # OTP generation: 3 per hour per identifier
    OTP_GENERATE = RateLimitPolicy(
        window_seconds=3600,
        max_requests=3,
        block_seconds=3600,
    )

    # OTP verification: 5 attempts per 15 minutes
    OTP_VERIFY = RateLimitPolicy(
        window_seconds=900,
        max_requests=5,
        block_seconds=1800,
    )

    #  API endpoint policies by plan 
    # Burst: short window (1 min), sustained: long window (1 hour)

    # Free plan: 30 req/min burst, 500 req/hour sustained
    API_FREE_BURST = RateLimitPolicy(window_seconds=60, max_requests=30)
    API_FREE_SUSTAINED = RateLimitPolicy(window_seconds=3600, max_requests=500)

    # Starter: 60/min, 2000/hour
    API_STARTER_BURST = RateLimitPolicy(window_seconds=60, max_requests=60)
    API_STARTER_SUSTAINED = RateLimitPolicy(window_seconds=3600, max_requests=2000)

    # Professional: 200/min, 10000/hour
    API_PROFESSIONAL_BURST = RateLimitPolicy(window_seconds=60, max_requests=200)
    API_PROFESSIONAL_SUSTAINED = RateLimitPolicy(window_seconds=3600, max_requests=10000)

    # Enterprise: 1000/min, 100000/hour
    API_ENTERPRISE_BURST = RateLimitPolicy(window_seconds=60, max_requests=1000)
    API_ENTERPRISE_SUSTAINED = RateLimitPolicy(window_seconds=3600, max_requests=100000)

    #  Brute-force detection 
    # Very strict: 100 requests / 10 seconds from single IP → immediate block
    BRUTE_FORCE_DETECTION = RateLimitPolicy(
        window_seconds=10,
        max_requests=100,
        block_seconds=3600,
        penalty_multiplier=3.0,
        max_block_seconds=86400,
    )

    # Credential stuffing: many accounts from one IP
    CREDENTIAL_STUFFING = RateLimitPolicy(
        window_seconds=60,
        max_requests=10,   # > 10 different accounts/min from same IP = suspicious
        block_seconds=3600,
        penalty_multiplier=2.0,
        max_block_seconds=86400,
    )

    @classmethod
    def api_burst_for_plan(cls, plan: str) -> RateLimitPolicy:
        return {
            "free":         cls.API_FREE_BURST,
            "starter":      cls.API_STARTER_BURST,
            "professional": cls.API_PROFESSIONAL_BURST,
            "enterprise":   cls.API_ENTERPRISE_BURST,
            "enterprise_plus": cls.API_ENTERPRISE_BURST,
        }.get(plan.lower(), cls.API_FREE_BURST)

    @classmethod
    def api_sustained_for_plan(cls, plan: str) -> RateLimitPolicy:
        return {
            "free":         cls.API_FREE_SUSTAINED,
            "starter":      cls.API_STARTER_SUSTAINED,
            "professional": cls.API_PROFESSIONAL_SUSTAINED,
            "enterprise":   cls.API_ENTERPRISE_SUSTAINED,
            "enterprise_plus": cls.API_ENTERPRISE_SUSTAINED,
        }.get(plan.lower(), cls.API_FREE_SUSTAINED)


#  Suspicious activity detector 

class SuspiciousActivityDetector:
    """
    Detects patterns indicative of automated attacks.
    Complements per-endpoint rate limiting.
    """

    @staticmethod
    def record_account_attempt(ip: str, username: str) -> None:
        """Track unique usernames tried from a single IP (credential stuffing detection)."""
        key = ns("suspicious", "cs", ip, "usernames")
        try:
            from infrastructure.cache.redis_client import get_redis
            r = get_redis()
            r.sadd(key, username)
            r.expire(key, 60)  # 1-minute window
            count = r.scard(key)
            if count >= 10:
                SuspiciousActivityDetector._flag_ip(ip, "credential_stuffing", count)
        except Exception as exc:
            logger.debug("[SuspiciousActivity] Redis error: %s", exc)

    @staticmethod
    def is_flagged(ip: str) -> bool:
        """Check if an IP is flagged for suspicious activity."""
        return cache_get(ns("suspicious", "flagged", ip)) is not None

    @staticmethod
    def _flag_ip(ip: str, reason: str, count: int) -> None:
        flag_key = ns("suspicious", "flagged", ip)
        if not cache_get(flag_key):
            cache_set(flag_key, {"reason": reason, "count": count}, 3600)
            logger.warning(
                "[SuspiciousActivity] IP flagged ip=%s reason=%s count=%d",
                hashlib.sha256(ip.encode()).hexdigest()[:12], reason, count,
            )
            # Emit to Sentry
            try:
                from infrastructure.observability.sentry import capture_message
                capture_message(
                    f"Suspicious activity detected: {reason} from IP (hashed={hashlib.sha256(ip.encode()).hexdigest()[:12]})",
                    level="warning",
                    context={"reason": reason, "count": count},
                )
            except Exception:
                pass

    @staticmethod
    def get_flag_reason(ip: str) -> Optional[str]:
        data = cache_get(ns("suspicious", "flagged", ip))
        return data.get("reason") if data else None
