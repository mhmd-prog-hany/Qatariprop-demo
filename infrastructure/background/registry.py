"""
infrastructure/background/registry.py
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Register all scheduled jobs and start the APScheduler — Phase 5.
ADDITIVE — called from web_main.py startup event.

Schedule (Qatar timezone, UTC+3):
  07:00  daily_report_job
  08:00  lease_expiry_job
  09:00  rent_reminder_job
  03:00  cleanup_job
  */10m  metrics_snapshot_job
  */4h   maintenance_escalation_job
  */5m   whatsapp_automation_job
"""
from __future__ import annotations

import logging

from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from infrastructure.background.scheduler import scheduler, _run_job_with_protection
from infrastructure.background.jobs import (
    rent_reminder_job,
    lease_expiry_job,
    maintenance_escalation_job,
    whatsapp_automation_job,
    daily_report_job,
    metrics_snapshot_job,
    cleanup_job,
)

logger = logging.getLogger(__name__)


def register_all_jobs() -> None:
    """
    Register all background jobs with the scheduler.
    Safe to call multiple times — replaces existing jobs by ID.
    """

    _register(
        "rent_reminder",
        rent_reminder_job,
        CronTrigger(hour=9, minute=0, timezone="Asia/Qatar"),
        "Rent reminder engine",
    )

    _register(
        "lease_expiry",
        lease_expiry_job,
        CronTrigger(hour=8, minute=0, timezone="Asia/Qatar"),
        "Lease expiry engine",
    )

    _register(
        "maintenance_escalation",
        maintenance_escalation_job,
        IntervalTrigger(hours=4),
        "Maintenance escalation engine",
    )

    _register(
        "whatsapp_automation",
        whatsapp_automation_job,
        IntervalTrigger(minutes=5),
        "WhatsApp automation engine",
    )

    _register(
        "daily_report",
        daily_report_job,
        CronTrigger(hour=7, minute=0, timezone="Asia/Qatar"),
        "Daily reporting engine",
    )

    _register(
        "metrics_snapshot",
        metrics_snapshot_job,
        IntervalTrigger(minutes=10),
        "Business metrics snapshot",
    )

    _register(
        "cleanup",
        cleanup_job,
        CronTrigger(hour=3, minute=0, timezone="Asia/Qatar"),
        "System cleanup job",
    )

    logger.info("[Background] All %d background jobs registered", 7)


def _register(job_id: str, fn, trigger, description: str) -> None:
    """Register a single job, replacing existing registration if present."""
    async def _protected():
        await _run_job_with_protection(job_id, fn)

    # Remove existing job silently
    try:
        scheduler.remove_job(job_id)
    except Exception:
        pass

    scheduler.add_job(
        _protected,
        trigger=trigger,
        id=job_id,
        name=description,
        replace_existing=True,
    )
    logger.debug("[Background] Registered job: %s (%s)", job_id, description)


def start_scheduler() -> None:
    """Start the APScheduler. Call from FastAPI lifespan startup."""
    try:
        if not scheduler.running:
            register_all_jobs()
            scheduler.start()
            logger.info("[Background] APScheduler started with %d jobs", len(scheduler.get_jobs()))
        else:
            logger.info("[Background] APScheduler already running")
    except Exception as exc:
        logger.error("[Background] Failed to start scheduler: %s", exc)


def stop_scheduler() -> None:
    """Stop the APScheduler gracefully. Call from FastAPI lifespan shutdown."""
    try:
        if scheduler.running:
            scheduler.shutdown(wait=True)
            logger.info("[Background] APScheduler stopped gracefully")
    except Exception as exc:
        logger.error("[Background] Error stopping scheduler: %s", exc)


def get_job_status() -> list[dict]:
    """Return status of all registered jobs (for monitoring endpoint)."""
    jobs = []
    for job in scheduler.get_jobs():
        jobs.append({
            "id": job.id,
            "name": job.name,
            "next_run": str(job.next_run_time) if job.next_run_time else None,
            "trigger": str(job.trigger),
        })
    return jobs
