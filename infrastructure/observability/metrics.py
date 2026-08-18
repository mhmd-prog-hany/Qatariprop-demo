"""
infrastructure/observability/metrics.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Prometheus metrics instrumentation for QatariProp — Phase 4.
ADDITIVE — does NOT modify any existing code.

Exposes:
  - HTTP request metrics (by method, path, status)
  - Authentication events (login success/fail, lockouts)
  - Authorization events
  - Database query metrics
  - Cache hit/miss/latency
  - Queue depth, job success/failure/retry
  - Scheduled job execution
  - External provider calls
  - Business metrics (active tenants, active contracts, overdue payments)
  - Rate limiting events
"""
from __future__ import annotations

import logging
import time

logger = logging.getLogger(__name__)

#  Prometheus import (graceful degradation if not installed) 

try:
    from prometheus_client import (
        Counter,
        Gauge,
        Histogram,
        Info,
        REGISTRY,
        CollectorRegistry,
        generate_latest,
        CONTENT_TYPE_LATEST,
        multiprocess,
    )
    _PROMETHEUS_AVAILABLE = True
except ImportError:
    _PROMETHEUS_AVAILABLE = False
    logger.warning("[Observability] prometheus_client not installed — metrics disabled")


def _make_counter(name, doc, labels=None):
    if not _PROMETHEUS_AVAILABLE:
        return _NoopMetric()
    return Counter(name, doc, labels or [])


def _make_gauge(name, doc, labels=None):
    if not _PROMETHEUS_AVAILABLE:
        return _NoopMetric()
    return Gauge(name, doc, labels or [])


def _make_histogram(name, doc, labels=None, buckets=None):
    if not _PROMETHEUS_AVAILABLE:
        return _NoopMetric()
    kwargs = {"labelnames": labels or []}
    if buckets:
        kwargs["buckets"] = buckets
    return Histogram(name, doc, **kwargs)


class _NoopMetric:
    """Silent no-op when prometheus_client is unavailable."""
    def labels(self, **_): return self
    def inc(self, *_, **__): pass
    def dec(self, *_, **__): pass
    def set(self, *_, **__): pass
    def observe(self, *_, **__): pass
    def time(self): return _NoopCtx()


class _NoopCtx:
    def __enter__(self): return self
    def __exit__(self, *_): pass


#  HTTP Metrics 

HTTP_REQUESTS = _make_counter(
    "qatariprop_http_requests_total",
    "Total HTTP requests",
    ["method", "endpoint", "status"],
)

HTTP_LATENCY = _make_histogram(
    "qatariprop_http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "endpoint"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
)

HTTP_IN_PROGRESS = _make_gauge(
    "qatariprop_http_requests_in_progress",
    "HTTP requests currently being processed",
    ["method", "endpoint"],
)

HTTP_ERRORS = _make_counter(
    "qatariprop_http_errors_total",
    "Total HTTP error responses (4xx/5xx)",
    ["method", "endpoint", "status"],
)


#  Authentication Metrics 

AUTH_LOGIN_ATTEMPTS = _make_counter(
    "qatariprop_auth_login_attempts_total",
    "Total login attempts",
    ["method", "result"],  # method: web|api|mobile, result: success|failure
)

AUTH_LOCKOUTS = _make_counter(
    "qatariprop_auth_lockouts_total",
    "Total account lockout events",
    ["reason"],  # ip_throttle|account_throttle|brute_force
)

AUTH_TOKEN_ISSUED = _make_counter(
    "qatariprop_auth_tokens_issued_total",
    "Total JWT tokens issued",
    ["type"],  # access|refresh
)

AUTH_TOKEN_REFRESH = _make_counter(
    "qatariprop_auth_token_refreshes_total",
    "Total token refresh operations",
    ["result"],  # success|failure
)

AUTH_ACTIVE_SESSIONS = _make_gauge(
    "qatariprop_auth_active_sessions",
    "Currently active user sessions",
)


#  Rate Limiting Metrics 

RATE_LIMIT_HITS = _make_counter(
    "qatariprop_rate_limit_hits_total",
    "Total rate limit violations",
    ["limiter", "endpoint"],
)

RATE_LIMIT_BLOCKED = _make_counter(
    "qatariprop_rate_limit_blocked_requests_total",
    "Total requests blocked by rate limiting",
    ["reason"],  # ip|account|endpoint|tenant
)


#  Database Metrics 

DB_QUERIES = _make_counter(
    "qatariprop_db_queries_total",
    "Total database queries executed",
    ["operation"],  # select|insert|update|delete
)

DB_QUERY_LATENCY = _make_histogram(
    "qatariprop_db_query_duration_seconds",
    "Database query duration in seconds",
    ["operation"],
    buckets=[0.001, 0.005, 0.01, 0.05, 0.1, 0.5, 1.0, 5.0],
)

DB_SLOW_QUERIES = _make_counter(
    "qatariprop_db_slow_queries_total",
    "Database queries exceeding slow threshold (1s)",
)

DB_CONNECTIONS = _make_gauge(
    "qatariprop_db_pool_connections",
    "Database connection pool stats",
    ["state"],  # checked_out|checked_in|overflow|invalid
)

DB_ERRORS = _make_counter(
    "qatariprop_db_errors_total",
    "Total database errors",
    ["error_type"],
)


#  Cache Metrics 

CACHE_HITS = _make_counter(
    "qatariprop_cache_hits_total",
    "Total cache hits",
)

CACHE_MISSES = _make_counter(
    "qatariprop_cache_misses_total",
    "Total cache misses",
)

CACHE_LATENCY = _make_histogram(
    "qatariprop_cache_operation_duration_seconds",
    "Redis operation duration in seconds",
    ["operation"],  # get|set|delete
    buckets=[0.0001, 0.0005, 0.001, 0.005, 0.01, 0.05, 0.1],
)

CACHE_EVICTIONS = _make_counter(
    "qatariprop_cache_evictions_total",
    "Total cache key evictions",
)

CACHE_MEMORY = _make_gauge(
    "qatariprop_cache_memory_bytes",
    "Redis memory usage in bytes",
)

CACHE_KEY_COUNT = _make_gauge(
    "qatariprop_cache_key_count",
    "Total keys in Redis",
)


#  Queue & Background Job Metrics 

JOB_ENQUEUED = _make_counter(
    "qatariprop_jobs_enqueued_total",
    "Total jobs enqueued",
    ["queue", "job_type"],
)

JOB_EXECUTED = _make_counter(
    "qatariprop_jobs_executed_total",
    "Total jobs executed",
    ["queue", "job_type", "result"],  # result: success|failure|retry
)

JOB_LATENCY = _make_histogram(
    "qatariprop_job_execution_duration_seconds",
    "Job execution duration in seconds",
    ["job_type"],
    buckets=[0.1, 0.5, 1.0, 5.0, 30.0, 60.0, 300.0],
)

JOB_QUEUE_DEPTH = _make_gauge(
    "qatariprop_job_queue_depth",
    "Current depth of each job queue",
    ["queue"],
)

JOB_FAILURES = _make_counter(
    "qatariprop_job_failures_total",
    "Total job failures",
    ["job_type", "error_type"],
)

JOB_RETRIES = _make_counter(
    "qatariprop_job_retries_total",
    "Total job retry attempts",
    ["job_type"],
)

JOB_DEAD_LETTER = _make_counter(
    "qatariprop_job_dead_letter_total",
    "Total jobs moved to dead-letter queue",
    ["job_type"],
)


#  Scheduled Job Metrics 

SCHEDULED_JOB_RUN = _make_counter(
    "qatariprop_scheduled_job_runs_total",
    "Total scheduled job executions",
    ["job_name", "result"],
)

SCHEDULED_JOB_LATENCY = _make_histogram(
    "qatariprop_scheduled_job_duration_seconds",
    "Scheduled job execution duration",
    ["job_name"],
    buckets=[0.1, 1.0, 10.0, 60.0, 300.0, 600.0],
)

SCHEDULED_JOB_LAST_RUN = _make_gauge(
    "qatariprop_scheduled_job_last_run_timestamp",
    "Unix timestamp of last successful job run",
    ["job_name"],
)


#  Business Metrics 

BUSINESS_ACTIVE_TENANTS = _make_gauge(
    "qatariprop_business_active_tenants",
    "Number of active tenants in the system",
)

BUSINESS_ACTIVE_CONTRACTS = _make_gauge(
    "qatariprop_business_active_contracts",
    "Number of active contracts",
)

BUSINESS_OVERDUE_PAYMENTS = _make_gauge(
    "qatariprop_business_overdue_payments",
    "Number of overdue payments",
)

BUSINESS_PENDING_MAINTENANCE = _make_gauge(
    "qatariprop_business_pending_maintenance",
    "Number of pending maintenance requests",
)

BUSINESS_OCCUPANCY_RATE = _make_gauge(
    "qatariprop_business_occupancy_rate",
    "Current portfolio occupancy rate (0.0–1.0)",
)

BUSINESS_API_CALLS = _make_counter(
    "qatariprop_business_api_calls_total",
    "Total API calls per company",
    ["company_id", "plan"],
)


#  External Provider Metrics 

EXTERNAL_PROVIDER_CALLS = _make_counter(
    "qatariprop_external_provider_calls_total",
    "Total external provider API calls",
    ["provider", "operation", "result"],
)

EXTERNAL_PROVIDER_LATENCY = _make_histogram(
    "qatariprop_external_provider_duration_seconds",
    "External provider call duration",
    ["provider"],
    buckets=[0.1, 0.5, 1.0, 2.5, 5.0, 10.0],
)


#  Metrics endpoint helper 

def generate_metrics() -> tuple[bytes, str]:
    """Generate Prometheus text format metrics."""
    if not _PROMETHEUS_AVAILABLE:
        return b"# prometheus_client not installed\n", "text/plain"
    # Collect Redis stats inline
    _collect_redis_stats()
    return generate_latest(), CONTENT_TYPE_LATEST


_last_evicted_keys = 0

def _collect_redis_stats() -> None:
    """Populate Redis gauge metrics from INFO command."""
    global _last_evicted_keys
    try:
        from infrastructure.cache.redis_client import get_redis
        r = get_redis()
        info = r.info()
        CACHE_MEMORY.set(info.get("used_memory", 0))
        CACHE_KEY_COUNT.set(info.get("db0", {}).get("keys", 0) if "db0" in info else 0)
        evictions = info.get("evicted_keys", 0)
        # evicted_keys from Redis INFO is a cumulative counter that only
        # ever grows (until Redis restarts). Our Prometheus CACHE_EVICTIONS
        # metric is itself a Counter, so we must .inc() it by the delta
        # since the last poll rather than overwrite it — Counters have no
        # .set(); the previous code called .labels() with no effect and
        # never recorded anything.
        delta = evictions - _last_evicted_keys
        if delta > 0:
            CACHE_EVICTIONS.inc(delta)
        # Redis restarted (counter reset) — resync baseline without a spike
        _last_evicted_keys = evictions
    except Exception:
        pass


#  Convenience context managers 

class timed_db_query:
    """Context manager to record DB query timing."""
    def __init__(self, operation: str = "select"):
        self.operation = operation
        self._start = 0.0

    def __enter__(self):
        self._start = time.monotonic()
        return self

    def __exit__(self, exc_type, *_):
        elapsed = time.monotonic() - self._start
        DB_QUERIES.labels(operation=self.operation).inc()
        DB_QUERY_LATENCY.labels(operation=self.operation).observe(elapsed)
        if elapsed > 1.0:
            DB_SLOW_QUERIES.inc()
        if exc_type:
            DB_ERRORS.labels(error_type=exc_type.__name__).inc()
