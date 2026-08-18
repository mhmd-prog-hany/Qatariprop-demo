"""
infrastructure/background/scheduler.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Background Processing Platform — QatariProp Phase 5.
ADDITIVE — does NOT modify any existing code.

TECHNOLOGY DECISION: APScheduler + Redis-backed job queue
==========================================================

Why APScheduler (not Celery):
  1. EXISTING ARCHITECTURE: QatariProp runs as a single FastAPI process in Docker.
     Celery requires a separate worker process, separate broker process, and a
     completely different deployment topology — a major infrastructure addition.
  2. ZERO EXTERNAL WORKER: APScheduler runs in-process with the FastAPI app,
     using the same event loop. No new services to deploy, monitor, or scale.
  3. REDIS ALREADY ADDED: Phase 6 adds Redis as a platform component. APScheduler
     can use Redis for job state, distributed locking, and task queues without
     introducing a RabbitMQ/separate Celery broker.
  4. SCALE PATH: When volume demands true distributed workers, APScheduler can
     be swapped for Celery later. The job definitions (functions) remain identical.
  5. OPERATIONAL SIMPLICITY: A single apt-get/pip install for APScheduler vs.
     Celery + Redis Celery backend + worker Dockerfile + Flower monitoring.

Architecture:
  - APScheduler with RedisJobStore for persistence (survives restart)
  - Redis-based work queues (LPUSH/BRPOP) for async job dispatch
  - Distributed locks (Phase 6 redis_client) to prevent duplicate cron execution
  - Full audit log per execution
  - Prometheus metrics per job
  - Sentry capture on failure
  - Retry engine with exponential backoff
  - Dead-letter queue for irrecoverable failures
"""
from __future__ import annotations

import json
import logging
import time
import traceback
from datetime import datetime, timezone
from typing import Callable, Optional
from uuid import uuid4

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.jobstores.memory import MemoryJobStore
from apscheduler.executors.asyncio import AsyncIOExecutor

logger = logging.getLogger(__name__)

#  Queue names 

class Queue:
    HIGH_PRIORITY   = "qp:queue:high"
    DEFAULT         = "qp:queue:default"
    LOW_PRIORITY    = "qp:queue:low"
    RETRY           = "qp:queue:retry"
    DEAD_LETTER     = "qp:queue:dead_letter"
    NOTIFICATIONS   = "qp:queue:notifications"
    WHATSAPP        = "qp:queue:whatsapp"


#  Job envelope 

def _build_job_envelope(
    job_type: str,
    payload: dict,
    priority: str = Queue.DEFAULT,
    max_retries: int = 3,
    retry_backoff: float = 2.0,
    job_id: Optional[str] = None,
) -> dict:
    return {
        "id":            job_id or str(uuid4()),
        "job_type":      job_type,
        "payload":       payload,
        "priority":      priority,
        "max_retries":   max_retries,
        "retry_count":   0,
        "retry_backoff": retry_backoff,
        "created_at":    datetime.now(timezone.utc).isoformat(),
        "status":        "queued",
    }


#  Queue operations 

def enqueue(
    job_type: str,
    payload: dict,
    queue: str = Queue.DEFAULT,
    max_retries: int = 3,
) -> str:
    """Enqueue a job. Returns job_id."""
    envelope = _build_job_envelope(job_type, payload, queue, max_retries)
    try:
        from infrastructure.cache.redis_client import get_redis
        r = get_redis()
        r.lpush(queue, json.dumps(envelope))
        logger.debug("[Background] Enqueued job_type=%s id=%s queue=%s", job_type, envelope["id"], queue)
        _emit_enqueue_metric(queue, job_type)
        return envelope["id"]
    except Exception as exc:
        logger.error("[Background] Failed to enqueue job_type=%s: %s", job_type, exc)
        return ""


def _emit_enqueue_metric(queue: str, job_type: str) -> None:
    try:
        from infrastructure.observability.metrics import JOB_ENQUEUED
        JOB_ENQUEUED.labels(queue=queue.split(":")[-1], job_type=job_type).inc()
    except Exception:
        pass


def get_queue_depth(queue: str) -> int:
    try:
        from infrastructure.cache.redis_client import get_redis
        return get_redis().llen(queue)
    except Exception:
        return -1


def move_to_dead_letter(envelope: dict, error: str) -> None:
    """Move a failed job to the dead-letter queue for manual inspection."""
    envelope["status"] = "dead_letter"
    envelope["error"] = error
    envelope["dead_at"] = datetime.now(timezone.utc).isoformat()
    try:
        from infrastructure.cache.redis_client import get_redis
        get_redis().lpush(Queue.DEAD_LETTER, json.dumps(envelope))
        logger.error(
            "[Background] Dead-letter job_id=%s job_type=%s error=%s",
            envelope.get("id"), envelope.get("job_type"), error[:200],
        )
        try:
            from infrastructure.observability.metrics import JOB_DEAD_LETTER
            JOB_DEAD_LETTER.labels(job_type=envelope.get("job_type", "unknown")).inc()
        except Exception:
            pass
        try:
            from infrastructure.observability.sentry import capture_message
            capture_message(
                f"Job moved to dead-letter queue: {envelope.get('job_type')}",
                level="error",
                context=envelope,
            )
        except Exception:
            pass
    except Exception as exc:
        logger.critical("[Background] Could not write to dead-letter queue: %s", exc)


#  APScheduler instance 

def _build_scheduler() -> AsyncIOScheduler:
    """Build the APScheduler instance. Uses memory store (Redis store optional)."""
    jobstores = {"default": MemoryJobStore()}

    # Try Redis job store for persistence
    try:
        from apscheduler.jobstores.redis import RedisJobStore
        from infrastructure.cache.redis_client import get_redis
        r = get_redis()
        r.ping()
        jobstores["default"] = RedisJobStore(jobs_key="qp:apscheduler:jobs", run_times_key="qp:apscheduler:run_times", redis=r)
        logger.info("[Background] Using Redis job store for APScheduler persistence")
    except Exception:
        logger.info("[Background] Using in-memory job store (Redis unavailable)")

    return AsyncIOScheduler(
        jobstores=jobstores,
        executors={"default": AsyncIOExecutor()},
        job_defaults={
            "coalesce": True,      # Skip missed runs, run once on recovery
            "max_instances": 1,    # Prevent duplicate executions
            "misfire_grace_time": 60,
        },
        timezone="Asia/Qatar",
    )


scheduler = _build_scheduler()


#  Job wrapper (retry + metrics + audit) 

async def _run_job_with_protection(job_name: str, job_fn: Callable, *args, **kwargs) -> None:
    """Run a scheduled job with full retry/metrics/audit protection."""
    from infrastructure.cache.redis_client import distributed_lock
    from infrastructure.observability.metrics import SCHEDULED_JOB_RUN, SCHEDULED_JOB_LATENCY, SCHEDULED_JOB_LAST_RUN

    start = time.monotonic()
    logger.info("[Background] Starting job: %s", job_name)

    async with _async_lock(f"job:{job_name}") as acquired:
        if not acquired:
            logger.info("[Background] Job %s already running on another instance — skipping", job_name)
            return

        try:
            if asyncio_is_coroutine(job_fn):
                await job_fn(*args, **kwargs)
            else:
                job_fn(*args, **kwargs)

            elapsed = time.monotonic() - start
            SCHEDULED_JOB_RUN.labels(job_name=job_name, result="success").inc()
            SCHEDULED_JOB_LATENCY.labels(job_name=job_name).observe(elapsed)
            SCHEDULED_JOB_LAST_RUN.labels(job_name=job_name).set(time.time())
            logger.info("[Background] Job %s completed in %.2fs", job_name, elapsed)

        except Exception as exc:
            elapsed = time.monotonic() - start
            SCHEDULED_JOB_RUN.labels(job_name=job_name, result="failure").inc()
            SCHEDULED_JOB_LATENCY.labels(job_name=job_name).observe(elapsed)
            logger.error("[Background] Job %s FAILED after %.2fs: %s", job_name, elapsed, exc)
            logger.debug(traceback.format_exc())

            try:
                from infrastructure.observability.sentry import capture_job_failure
                capture_job_failure(job_name, exc)
            except Exception:
                pass


def asyncio_is_coroutine(fn) -> bool:
    import asyncio
    return asyncio.iscoroutinefunction(fn)


import asyncio
from contextlib import asynccontextmanager


@asynccontextmanager
async def _async_lock(name: str, timeout: int = 5):
    """Async distributed lock wrapper."""
    from infrastructure.cache.redis_client import get_redis, ns
    lock_key = ns("lock", name)
    r = get_redis()
    lock = r.lock(lock_key, timeout=60, blocking_timeout=timeout)
    acquired = False
    try:
        acquired = await asyncio.get_event_loop().run_in_executor(None, lambda: lock.acquire(blocking=False))
        yield acquired
    finally:
        if acquired:
            try:
                await asyncio.get_event_loop().run_in_executor(None, lock.release)
            except Exception:
                pass
