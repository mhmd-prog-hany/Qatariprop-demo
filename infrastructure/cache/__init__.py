"""infrastructure/cache — Enterprise Redis Platform Layer."""
from infrastructure.cache.redis_client import (
    cache_delete,
    cache_delete_pattern,
    cache_get,
    cache_increment,
    cache_set,
    cache_ttl,
    distributed_lock,
    get_redis,
    ns,
    ping,
)
from infrastructure.cache.cache_manager import (
    AnalyticsCache,
    ConfigCache,
    DashboardCache,
    QueryCache,
    SessionStore,
    cached,
)

__all__ = [
    "get_redis", "ping", "ns",
    "cache_get", "cache_set", "cache_delete", "cache_delete_pattern",
    "cache_increment", "cache_ttl", "distributed_lock", "cached",
    "QueryCache", "DashboardCache", "AnalyticsCache", "ConfigCache", "SessionStore",
]
