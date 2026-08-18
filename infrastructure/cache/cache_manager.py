"""
infrastructure/cache/cache_manager.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Domain-specific cache managers for QatariProp.
ADDITIVE — does NOT modify any existing code.

Cache domains and TTLs:
  - query_cache:       ORM query results          — 5 min
  - dashboard_cache:   KPI dashboard snapshots    — 2 min
  - analytics_cache:   Heavy analytics reports    — 10 min
  - config_cache:      Company settings/flags     — 30 min
  - session_store:     Distributed sessions       — JWT_EXPIRE_MINUTES
  - notification_queue: Pending push notifications
"""
from __future__ import annotations

import logging
from typing import Any, Callable, Optional, TypeVar

from infrastructure.cache.redis_client import (
    cache_delete,
    cache_delete_pattern,
    cache_get,
    cache_set,
    ns,
)

logger = logging.getLogger(__name__)

T = TypeVar("T")

#  TTL constants 

QUERY_CACHE_TTL     = 300    # 5 min
DASHBOARD_CACHE_TTL = 120    # 2 min
ANALYTICS_CACHE_TTL = 600    # 10 min
CONFIG_CACHE_TTL    = 1800   # 30 min
SESSION_TTL         = 28800  # 8 h — matches JWT_EXPIRE_MINUTES default


#  Query Cache 

class QueryCache:
    """Cache for SQLAlchemy ORM query results. Keyed by owner_id + query signature."""

    PREFIX = "query"

    @staticmethod
    def key(owner_id: int, query_sig: str) -> str:
        return ns(QueryCache.PREFIX, str(owner_id), query_sig)

    @staticmethod
    def get(owner_id: int, query_sig: str) -> Optional[Any]:
        return cache_get(QueryCache.key(owner_id, query_sig))

    @staticmethod
    def set(owner_id: int, query_sig: str, value: Any, ttl: int = QUERY_CACHE_TTL) -> bool:
        return cache_set(QueryCache.key(owner_id, query_sig), value, ttl)

    @staticmethod
    def invalidate_owner(owner_id: int) -> int:
        """Invalidate all query cache entries for an owner (on data mutation)."""
        pattern = ns(QueryCache.PREFIX, str(owner_id), "*")
        return cache_delete_pattern(pattern)

    @staticmethod
    def invalidate_all() -> int:
        return cache_delete_pattern(ns(QueryCache.PREFIX, "*"))


#  Dashboard Cache 

class DashboardCache:
    """Cache for dashboard KPI snapshots. Short TTL for near-real-time feel."""

    PREFIX = "dashboard"

    @staticmethod
    def key(owner_id: int, section: str = "main") -> str:
        return ns(DashboardCache.PREFIX, str(owner_id), section)

    @staticmethod
    def get(owner_id: int, section: str = "main") -> Optional[Any]:
        return cache_get(DashboardCache.key(owner_id, section))

    @staticmethod
    def set(owner_id: int, data: Any, section: str = "main", ttl: int = DASHBOARD_CACHE_TTL) -> bool:
        return cache_set(DashboardCache.key(owner_id, section), data, ttl)

    @staticmethod
    def invalidate(owner_id: int) -> int:
        return cache_delete_pattern(ns(DashboardCache.PREFIX, str(owner_id), "*"))

    @staticmethod
    def invalidate_all() -> int:
        return cache_delete_pattern(ns(DashboardCache.PREFIX, "*"))


#  Analytics Cache 

class AnalyticsCache:
    """Cache for heavy analytics computations (revenue trends, occupancy, etc.)."""

    PREFIX = "analytics"

    @staticmethod
    def key(owner_id: int, report_type: str, period: str) -> str:
        return ns(AnalyticsCache.PREFIX, str(owner_id), report_type, period)

    @staticmethod
    def get(owner_id: int, report_type: str, period: str) -> Optional[Any]:
        return cache_get(AnalyticsCache.key(owner_id, report_type, period))

    @staticmethod
    def set(owner_id: int, report_type: str, period: str, data: Any, ttl: int = ANALYTICS_CACHE_TTL) -> bool:
        return cache_set(AnalyticsCache.key(owner_id, report_type, period), data, ttl)

    @staticmethod
    def invalidate_owner(owner_id: int) -> int:
        return cache_delete_pattern(ns(AnalyticsCache.PREFIX, str(owner_id), "*"))


#  Configuration Cache 

class ConfigCache:
    """Cache for company settings, feature flags, subscription plans."""

    PREFIX = "config"

    @staticmethod
    def key(company_id: int, section: str = "settings") -> str:
        return ns(ConfigCache.PREFIX, str(company_id), section)

    @staticmethod
    def get(company_id: int, section: str = "settings") -> Optional[Any]:
        return cache_get(ConfigCache.key(company_id, section))

    @staticmethod
    def set(company_id: int, data: Any, section: str = "settings", ttl: int = CONFIG_CACHE_TTL) -> bool:
        return cache_set(ConfigCache.key(company_id, section), data, ttl)

    @staticmethod
    def invalidate(company_id: int) -> int:
        return cache_delete_pattern(ns(ConfigCache.PREFIX, str(company_id), "*"))


#  Session Store 

class SessionStore:
    """
    Distributed session management via Redis.
    Supplements Starlette's SessionMiddleware with server-side revocation.
    """

    PREFIX = "session"

    @staticmethod
    def key(session_id: str) -> str:
        return ns(SessionStore.PREFIX, session_id)

    @staticmethod
    def get(session_id: str) -> Optional[dict]:
        return cache_get(SessionStore.key(session_id))

    @staticmethod
    def set(session_id: str, data: dict, ttl: int = SESSION_TTL) -> bool:
        return cache_set(SessionStore.key(session_id), data, ttl)

    @staticmethod
    def delete(session_id: str) -> bool:
        return cache_delete(SessionStore.key(session_id))

    @staticmethod
    def is_revoked(session_id: str) -> bool:
        """Check if a session has been explicitly revoked."""
        revoke_key = ns(SessionStore.PREFIX, "revoked", session_id)
        from infrastructure.cache.redis_client import cache_get as cg
        return cg(revoke_key) is not None

    @staticmethod
    def revoke(session_id: str, ttl: int = SESSION_TTL) -> bool:
        """Mark a session as revoked (e.g., forced logout)."""
        revoke_key = ns(SessionStore.PREFIX, "revoked", session_id)
        return cache_set(revoke_key, True, ttl)


#  Cache-aside decorator 

def cached(key_fn: Callable[..., str], ttl: int = QUERY_CACHE_TTL):
    """
    Decorator: cache-aside pattern.

    Usage:
        @cached(key_fn=lambda uid: ns("props", str(uid)), ttl=300)
        def get_properties(owner_id: int): ...
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        def wrapper(*args, **kwargs) -> T:
            key = key_fn(*args, **kwargs)
            cached_value = cache_get(key)
            if cached_value is not None:
                return cached_value
            result = func(*args, **kwargs)
            if result is not None:
                cache_set(key, result, ttl)
            return result
        wrapper.__name__ = func.__name__
        wrapper.__doc__ = func.__doc__
        return wrapper
    return decorator
