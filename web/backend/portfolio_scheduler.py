"""Scheduled background portfolio refresh (local backend only).

A single ``asyncio`` task started in ``main.lifespan`` sleeps for a configured
interval and, each tick, reuses the existing ``portfolio_refresh`` worker chain
(TCF pull -> rate-limit sleep -> Activity-Daily pull -> snapshot -> reconcile).
No cron/Celery/APScheduler dependency -- just ``asyncio.sleep`` on the existing
event loop and the shared portfolio ThreadPoolExecutor.

It stays out of the way of the manual ``POST /api/portfolio/refresh`` path: it
skips a tick when a refresh is already in progress (single-flight guard), when a
successful Flex pull already landed within the interval, or when Flex is not
configured. It is disabled unless ``PORTFOLIO_REFRESH_INTERVAL_SECONDS`` is set,
and always disabled in cloud mode (that scheduling lives in a separate branch).
"""

from __future__ import annotations

import asyncio
import functools
import logging
import os
from concurrent.futures import Executor

from fastapi import FastAPI

from tradingagents.storage.artifacts import is_cloud_mode

from .portfolio_refresh import (
    has_recent_successful_pull,
    is_refresh_available,
    refresh_in_progress,
    refresh_job_store,
    run_portfolio_refresh_worker,
)

logger = logging.getLogger(__name__)

INTERVAL_ENV_VAR = "PORTFOLIO_REFRESH_INTERVAL_SECONDS"

# IBKR Flex data is only end-of-day-ish, so a 4-6 hour cadence is plenty and
# stays well clear of the rate limits. This is the recommended value to set the
# env var to; the scheduler stays off until the var is set.
RECOMMENDED_INTERVAL_SECONDS = 6 * 3600


def get_refresh_interval_seconds() -> float | None:
    """Parse the interval env var. Unset, blank, non-numeric, or <=0 -> None (disabled)."""
    raw = os.environ.get(INTERVAL_ENV_VAR)
    if raw is None or not raw.strip():
        return None
    try:
        value = float(raw)
    except ValueError:
        logger.warning(
            "invalid %s=%r; scheduled portfolio refresh disabled", INTERVAL_ENV_VAR, raw
        )
        return None
    if value <= 0:
        return None
    return value


async def run_scheduled_refresh_once(executor: Executor, interval: float) -> str:
    """One scheduler tick. Returns the decision as a short status string.

    Values: ``skipped-unavailable``, ``skipped-fresh``, ``skipped-inflight``,
    ``triggered``. Skips are the common, healthy case; only ``triggered`` runs
    the worker chain.
    """
    available, reason = is_refresh_available()
    if not available:
        logger.info("scheduled refresh skipped: Flex not configured (%s)", reason)
        return "skipped-unavailable"

    if has_recent_successful_pull(interval):
        logger.info("scheduled refresh skipped: successful pull within interval")
        return "skipped-fresh"

    if refresh_in_progress():
        logger.info("scheduled refresh skipped: a refresh is already in progress")
        return "skipped-inflight"

    job = refresh_job_store.create()
    loop = asyncio.get_event_loop()
    await loop.run_in_executor(
        executor,
        functools.partial(
            run_portfolio_refresh_worker,
            job.job_id,
            refresh_job_store,
            None,
            None,
            on_conflict="skip",
        ),
    )
    logger.info("scheduled refresh triggered (job_id=%s)", job.job_id)
    return "triggered"


async def scheduled_refresh_loop(executor: Executor, interval: float) -> None:
    """Sleep-driven loop. A failing tick is logged and the loop retries next interval."""
    while True:
        try:
            await run_scheduled_refresh_once(executor, interval)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception(
                "scheduled portfolio refresh tick failed; retrying next interval"
            )
        await asyncio.sleep(interval)


def start_scheduled_refresh(app: FastAPI) -> asyncio.Task | None:
    """Start the loop as a background task, or return None when it should stay off."""
    interval = get_refresh_interval_seconds()
    if interval is None:
        return None
    if is_cloud_mode():
        logger.info("scheduled portfolio refresh disabled in cloud mode")
        return None
    logger.info("scheduled portfolio refresh enabled: every %ss", interval)
    return asyncio.create_task(
        scheduled_refresh_loop(app.state.portfolio_executor, interval)
    )
