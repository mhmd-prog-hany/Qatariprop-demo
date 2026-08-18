"""
infrastructure/cache/redis_client.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Enterprise Redis Platform Layer — QatariProp Phase 6.
ADDITIVE — does NOT modify any existing code.

Provides a singleton, connection-pooled Redis client with:
  - Health check & reconnection
  - Configurable key namespacing (prevents cross-environment pollution)
  - Metrics hooks for Prometheus (Phase 4)
  - Structured logging
"""
from __future__ import annotations

import json
import logging
import time
from contextlib import contextmanager
from typing import Any, Generator, Optional

import redis
from redis.connection import ConnectionPool
from redis.exceptions import ConnectionError, RedisError, TimeoutError

from infrastructure.config.settings import get_settings

logger = logging.getLogger(__name__)

#  Singleton client 

_pool: Optional[ConnectionPool] = None
_client: Optional[redis.Redis] = None


def _build_pool() -> ConnectionPool:
    settings = get_settings()
    url = getattr(settings, "REDIS_URL", "redis://localhost:6379/0")
    return redis.ConnectionPool.from_url(
        url,
        max_connections=getattr(settings, "REDIS_MAX_CONNECTIONS", 50),
        socket_connect_timeout=2,
        socket_timeout=2,
        health_check_interval=30,
        decode_responses=True,
    )


def get_redis() -> redis.Redis:
    """Return the shared Redis client. Initialises pool on first call."""
    global _pool, _client
    if _client is None:
        _pool = _build_pool()
        _client = redis.Redis(connection_pool=_pool)
        logger.info("[Redis] Connection pool initialised")
    return _client


def ping() -> bool:
    """Health check — returns True if Redis is reachable."""
    try:
        return get_redis().ping()
    except (ConnectionError, TimeoutError, RedisError):
        return False


#  Namespace helper 

_NS = "qp"  # global namespace prefix


def ns(*parts: str) -> str:
    """Build a namespaced Redis key: qp:<part1>:<part2>:..."""
    return ":".join([_NS] + list(parts))


#  Generic cache helpers 

def cache_get(key: str) -> Optional[Any]:
    """Get JSON-serialised value. Returns None on miss or error."""
    try:
        t0 = time.monotonic()
        raw = get_redis().get(key)
        _record_latency("get", time.monotonic() - t0)
        if raw is None:
            _record_miss(key)
            return None
        _record_hit(key)
        return json.loads(raw)
    except (RedisError, json.JSONDecodeError) as exc:
        logger.warning("[Redis] cache_get error key=%s: %s", key, exc)
        return None


def cache_set(key: str, value: Any, ttl: int = 300) -> bool:
    """Set JSON-serialised value with TTL (seconds). Returns success."""
    try:
        t0 = time.monotonic()
        raw = json.dumps(value, default=str)
        result = get_redis().setex(key, ttl, raw)
        _record_latency("set", time.monotonic() - t0)
        return bool(result)
    except (RedisError, TypeError) as exc:
        logger.warning("[Redis] cache_set error key=%s: %s", key, exc)
        return False


def cache_delete(key: str) -> bool:
    try:
        return bool(get_redis().delete(key))
    except RedisError as exc:
        logger.warning("[Redis] cache_delete error key=%s: %s", key, exc)
        return False


def cache_delete_pattern(pattern: str) -> int:
    """Delete all keys matching a glob pattern. Returns count deleted."""
    try:
        r = get_redis()
        keys = list(r.scan_iter(match=pattern, count=1000))
        if not keys:
            return 0
        pipe = r.pipeline()
        for k in keys:
            pipe.delete(k)
        results = pipe.execute()
        count = sum(1 for r in results if r)
        logger.debug("[Redis] Deleted %d keys matching %s", count, pattern)
        return count
    except RedisError as exc:
        logger.warning("[Redis] cache_delete_pattern error pattern=%s: %s", pattern, exc)
        return 0


def cache_increment(key: str, amount: int = 1, ttl: Optional[int] = None) -> int:
    """Increment a counter. Optionally set TTL only if key is new.

    SECURITY NOTE: On Redis failure this returns REDIS_DOWN_SENTINEL (a very
    large integer) so callers that use the return value for rate-limiting will
    treat the request as OVER limit rather than silently bypassing protection.
    """
    REDIS_DOWN_SENTINEL = 999_999  # forces rate-limit rejection on Redis failure
    try:
        r = get_redis()
        pipe = r.pipeline()
        pipe.incrby(key, amount)
        if ttl:
            pipe.expire(key, ttl, nx=True)   # nx=True: only set if not already set
        results = pipe.execute()
        return int(results[0])
    except RedisError as exc:
        logger.critical(
            "[Redis] SECURITY: cache_increment FAILED — rate limiting is NOT enforced for key=%s. "
            "Fix Redis connectivity immediately. Error: %s",
            key, exc,
        )
        return REDIS_DOWN_SENTINEL


def cache_is_redis_available() -> bool:
    """Quick liveness ping. Use to gate behaviour that must degrade safely."""
    try:
        get_redis().ping()
        return True
    except RedisError:
        return False


def cache_ttl(key: str) -> int:
    """Return remaining TTL in seconds (-1 = no expiry, -2 = does not exist)."""
    try:
        return get_redis().ttl(key)
    except RedisError:
        return -2


#  Distributed lock 

@contextmanager
def distributed_lock(
    name: str,
    timeout: int = 10,
    blocking: bool = True,
    blocking_timeout: float = 5.0,
) -> Generator[bool, None, None]:
    """
    Context manager for a Redis-backed distributed lock.

    Usage:
        with distributed_lock("job:rent_reminders") as acquired:
            if acquired:
                run_job()
    """
    lock_key = ns("lock", name)
    r = get_redis()
    lock = r.lock(lock_key, timeout=timeout, blocking_timeout=blocking_timeout)
    acquired = False
    try:
        acquired = lock.acquire(blocking=blocking)
        yield acquired
    finally:
        if acquired:
            try:
                lock.release()
            except RedisError:
                pass


#  Internal metric stubs (wired to Prometheus in Phase 4) 

def _record_hit(key: str) -> None:
    try:
        from infrastructure.observability.metrics import CACHE_HITS
        CACHE_HITS.inc()
    except ImportError:
        pass


def _record_miss(key: str) -> None:
    try:
        from infrastructure.observability.metrics import CACHE_MISSES
        CACHE_MISSES.inc()
    except ImportError:
        pass


def _record_latency(op: str, seconds: float) -> None:
    try:
        from infrastructure.observability.metrics import CACHE_LATENCY
        CACHE_LATENCY.labels(operation=op).observe(seconds)
    except ImportError:
        pass


def cache_scan_keys(pattern: str) -> list[str]:
    """Return all keys matching *pattern* using SCAN (non-blocking)."""
    try:
        r = get_redis()
        return [k.decode() if isinstance(k, bytes) else k for k in r.scan_iter(pattern)]
    except RedisError as exc:
        logger.warning("[Redis] cache_scan_keys error pattern=%s: %s", pattern, exc)
        return []
