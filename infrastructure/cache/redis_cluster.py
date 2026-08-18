"""
infrastructure/cache/redis_cluster.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Phase 7 — Redis Cluster Architecture for QatariProp.
ADDITIVE — does NOT modify existing redis_client.py or cache_manager.py.

Provides:
  - Cluster-aware Redis connection (falls back to standalone for dev)
  - Tenant-aware key isolation (owner_id always embedded in key namespace)
  - Distributed locking for cross-node coordination
  - Cache observability hooks (Prometheus-compatible)
  - Health + readiness probes for load-balancer integration
"""
from __future__ import annotations

import json
import logging
import time
import uuid
from contextlib import contextmanager
from typing import Any, Generator, Optional

import redis
from redis.exceptions import ConnectionError, RedisError, TimeoutError

from infrastructure.config.settings import get_settings

logger = logging.getLogger(__name__)

#  Singleton cluster-aware client 

_cluster_client: Optional[redis.Redis] = None


def get_cluster_client() -> redis.Redis:
    """
    Return a Redis client.  In production (REDIS_CLUSTER_MODE=true), uses
    Redis Cluster; otherwise uses the existing connection pool from redis_client.
    Falls back gracefully to standalone Redis for dev/test environments.
    """
    global _cluster_client
    if _cluster_client is not None:
        return _cluster_client

    settings = get_settings()
    cluster_mode = getattr(settings, "REDIS_CLUSTER_MODE", "false").lower() == "true"

    if cluster_mode:
        startup_nodes = _parse_cluster_nodes(
            getattr(settings, "REDIS_CLUSTER_NODES", "localhost:7000")
        )
        try:
            from redis.cluster import RedisCluster
            _cluster_client = RedisCluster(
                startup_nodes=startup_nodes,
                decode_responses=True,
                skip_full_coverage_check=True,
                socket_connect_timeout=2,
                socket_timeout=2,
            )
            logger.info("[Phase7] Redis Cluster connected — nodes: %s", startup_nodes)
        except Exception as exc:
            logger.warning(
                "[Phase7] Redis Cluster init failed (%s) — falling back to standalone", exc
            )
            _cluster_client = _standalone_client()
    else:
        _cluster_client = _standalone_client()

    return _cluster_client


def _standalone_client() -> redis.Redis:
    """Create a connection-pooled standalone Redis client."""
    from infrastructure.cache.redis_client import get_redis
    return get_redis()


def _parse_cluster_nodes(nodes_str: str) -> list[dict]:
    """Parse 'host:port,host:port' into RedisCluster startup_nodes format."""
    nodes = []
    for node in nodes_str.split(","):
        host, _, port = node.strip().partition(":")
        nodes.append({"host": host, "port": int(port or 6379)})
    return nodes


#  Tenant-Aware Key Namespace 

_NS = "qp7"  # Phase 7 namespace — separate from Phase 6's 'qp'


def tenant_ns(owner_id: int, *parts: str) -> str:
    """
    Build a tenant-isolated Redis key.
    Pattern: qp7:t{owner_id}:<part1>:<part2>:...

    All Phase 7 cache operations MUST use this function to guarantee
    complete tenant isolation across cluster nodes.
    """
    return ":".join([_NS, f"t{owner_id}"] + list(parts))


def global_ns(*parts: str) -> str:
    """Build a global (non-tenant) Redis key: qp7:global:<parts>"""
    return ":".join([_NS, "global"] + list(parts))


#  Tenant-Aware Cache Operations 

def tenant_cache_get(owner_id: int, key_suffix: str) -> Optional[Any]:
    """Get a tenant-isolated cached value."""
    key = tenant_ns(owner_id, key_suffix)
    try:
        t0 = time.monotonic()
        raw = get_cluster_client().get(key)
        _observe_latency("get", time.monotonic() - t0, owner_id)
        if raw is None:
            _observe_miss(owner_id)
            return None
        _observe_hit(owner_id)
        return json.loads(raw)
    except (RedisError, json.JSONDecodeError) as exc:
        logger.warning("[Phase7] tenant_cache_get owner=%d key=%s: %s", owner_id, key, exc)
        return None


def tenant_cache_set(
    owner_id: int,
    key_suffix: str,
    value: Any,
    ttl: int = 300,
) -> bool:
    """Set a tenant-isolated cached value with TTL."""
    key = tenant_ns(owner_id, key_suffix)
    try:
        raw = json.dumps(value, default=str)
        result = get_cluster_client().setex(key, ttl, raw)
        return bool(result)
    except (RedisError, TypeError) as exc:
        logger.warning("[Phase7] tenant_cache_set owner=%d key=%s: %s", owner_id, key, exc)
        return False


def tenant_cache_delete(owner_id: int, key_suffix: str) -> bool:
    """Delete a single tenant-isolated cache key."""
    key = tenant_ns(owner_id, key_suffix)
    try:
        return bool(get_cluster_client().delete(key))
    except RedisError as exc:
        logger.warning("[Phase7] tenant_cache_delete owner=%d: %s", owner_id, exc)
        return False


def tenant_cache_invalidate_all(owner_id: int, prefix: str = "*") -> int:
    """
    Invalidate all cache keys for a tenant matching an optional prefix.
    Uses SCAN to avoid blocking the server (safe for production use).
    Note: In cluster mode, scans only the node owning the hash slot.
    """
    pattern = tenant_ns(owner_id, prefix)
    try:
        r = get_cluster_client()
        deleted = 0
        cursor = 0
        while True:
            cursor, keys = r.scan(cursor=cursor, match=pattern, count=500)
            if keys:
                pipe = r.pipeline()
                for k in keys:
                    pipe.delete(k)
                results = pipe.execute()
                deleted += sum(1 for x in results if x)
            if cursor == 0:
                break
        logger.debug("[Phase7] Invalidated %d keys for owner=%d pattern=%s", deleted, owner_id, pattern)
        return deleted
    except RedisError as exc:
        logger.warning("[Phase7] tenant_cache_invalidate_all owner=%d: %s", owner_id, exc)
        return 0


#  Distributed Session Store (Tenant-Isolated) 

SESSION_TTL = 28800  # 8 hours


class TenantSessionStore:
    """
    Distributed session storage with owner-level isolation.
    Supplements Starlette's cookie-based sessions with server-side
    revocation and cross-node persistence.
    """

    @staticmethod
    def session_key(owner_id: int, session_id: str) -> str:
        return tenant_ns(owner_id, "session", session_id)

    @staticmethod
    def revoke_key(owner_id: int, session_id: str) -> str:
        return tenant_ns(owner_id, "session_revoked", session_id)

    @classmethod
    def get(cls, owner_id: int, session_id: str) -> Optional[dict]:
        """Retrieve session data. Returns None if missing or revoked."""
        if cls.is_revoked(owner_id, session_id):
            return None
        key = cls.session_key(owner_id, session_id)
        try:
            raw = get_cluster_client().get(key)
            return json.loads(raw) if raw else None
        except (RedisError, json.JSONDecodeError) as exc:
            logger.warning("[Phase7] TenantSessionStore.get error: %s", exc)
            return None

    @classmethod
    def set(cls, owner_id: int, session_id: str, data: dict, ttl: int = SESSION_TTL) -> bool:
        """Store session data with TTL."""
        key = cls.session_key(owner_id, session_id)
        try:
            raw = json.dumps(data, default=str)
            return bool(get_cluster_client().setex(key, ttl, raw))
        except (RedisError, TypeError) as exc:
            logger.warning("[Phase7] TenantSessionStore.set error: %s", exc)
            return False

    @classmethod
    def delete(cls, owner_id: int, session_id: str) -> bool:
        """Delete session on logout."""
        key = cls.session_key(owner_id, session_id)
        try:
            return bool(get_cluster_client().delete(key))
        except RedisError as exc:
            logger.warning("[Phase7] TenantSessionStore.delete error: %s", exc)
            return False

    @classmethod
    def revoke(cls, owner_id: int, session_id: str, ttl: int = SESSION_TTL) -> bool:
        """Revoke a session (forced logout — token remains in cookie but is blocked)."""
        revoke_key = cls.revoke_key(owner_id, session_id)
        try:
            return bool(get_cluster_client().setex(revoke_key, ttl, "1"))
        except RedisError as exc:
            logger.warning("[Phase7] TenantSessionStore.revoke error: %s", exc)
            return False

    @classmethod
    def is_revoked(cls, owner_id: int, session_id: str) -> bool:
        revoke_key = cls.revoke_key(owner_id, session_id)
        try:
            return get_cluster_client().exists(revoke_key) > 0
        except RedisError:
            return False

    @classmethod
    def revoke_all_for_owner(cls, owner_id: int) -> int:
        """Revoke ALL sessions for an owner (e.g., password reset, account suspension)."""
        pattern = tenant_ns(owner_id, "session", "*")
        try:
            r = get_cluster_client()
            deleted = 0
            cursor = 0
            while True:
                cursor, keys = r.scan(cursor=cursor, match=pattern, count=200)
                for k in keys:
                    # Extract session_id from key and mark revoked
                    session_id = k.split(":")[-1]
                    cls.revoke(owner_id, session_id)
                    r.delete(k)
                    deleted += 1
                if cursor == 0:
                    break
            logger.info("[Phase7] Revoked %d sessions for owner=%d", deleted, owner_id)
            return deleted
        except RedisError as exc:
            logger.warning("[Phase7] revoke_all_for_owner owner=%d: %s", owner_id, exc)
            return 0


#  Distributed Lock (Cross-Node Safe) 

@contextmanager
def tenant_distributed_lock(
    owner_id: int,
    resource: str,
    timeout: int = 30,
    blocking_timeout: float = 10.0,
) -> Generator[bool, None, None]:
    """
    Tenant-scoped distributed lock using Redis SET NX PX (Redlock-compatible).
    Safe across multiple application nodes.

    Usage:
        with tenant_distributed_lock(owner_id, "rent_processing") as acquired:
            if acquired:
                process_rent()
    """
    lock_key = tenant_ns(owner_id, "lock", resource)
    lock_value = str(uuid.uuid4())
    r = get_cluster_client()
    acquired = False
    deadline = time.monotonic() + blocking_timeout

    try:
        while time.monotonic() < deadline:
            result = r.set(lock_key, lock_value, nx=True, ex=timeout)
            if result:
                acquired = True
                break
            time.sleep(0.05)

        yield acquired
    finally:
        if acquired:
            try:
                # Atomic check-and-delete (Lua script for cluster safety)
                lua = """
                    if redis.call('get', KEYS[1]) == ARGV[1] then
                        return redis.call('del', KEYS[1])
                    else
                        return 0
                    end
                """
                r.eval(lua, 1, lock_key, lock_value)
            except RedisError:
                pass


#  Health & Readiness Probes 

def redis_health_check() -> dict:
    """
    Comprehensive Redis health check for readiness probes.
    Returns structured status dict compatible with /health endpoint.
    """
    result = {
        "status": "healthy",
        "latency_ms": None,
        "connected_nodes": 1,
        "mode": "standalone",
        "error": None,
    }
    try:
        t0 = time.monotonic()
        r = get_cluster_client()

        # Check cluster info if available
        try:
            info = r.cluster_info()
            result["mode"] = "cluster"
            result["connected_nodes"] = info.get("cluster_known_nodes", 1)
        except (AttributeError, RedisError):
            pass

        # Ping
        r.ping()
        result["latency_ms"] = round((time.monotonic() - t0) * 1000, 2)

        # Write + read test
        test_key = global_ns("health_probe", str(uuid.uuid4()))
        r.set(test_key, "ok", ex=5)
        val = r.get(test_key)
        r.delete(test_key)
        if val != "ok":
            result["status"] = "degraded"
            result["error"] = "Read-after-write mismatch"

    except (ConnectionError, TimeoutError, RedisError) as exc:
        result["status"] = "unhealthy"
        result["error"] = str(exc)

    return result


#  Cache Observability 

def _observe_hit(owner_id: int) -> None:
    try:
        from infrastructure.observability.metrics import CACHE_HITS
        CACHE_HITS.inc()
    except ImportError:
        pass


def _observe_miss(owner_id: int) -> None:
    try:
        from infrastructure.observability.metrics import CACHE_MISSES
        CACHE_MISSES.inc()
    except ImportError:
        pass


def _observe_latency(op: str, seconds: float, owner_id: int) -> None:
    try:
        from infrastructure.observability.metrics import CACHE_LATENCY
        CACHE_LATENCY.labels(operation=op).observe(seconds)
    except ImportError:
        pass
