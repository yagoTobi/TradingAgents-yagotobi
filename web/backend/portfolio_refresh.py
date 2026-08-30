"""Portfolio refresh worker: Flex pull -> snapshot -> reconcile chain.

Triggered by ``POST /api/portfolio/refresh``. The (blocking, DB-touching)
pull->snapshot->reconcile chain runs on the shared portfolio ThreadPoolExecutor
so the event loop is never blocked, and progress is tracked in a tiny in-memory
``RefreshJobStore`` (a deliberately simpler thing than ``job_manager.JobManager``
-- no asyncio queue, no SSE, no request model).

Security contract: the IBKR Flex token is NEVER logged, printed, or returned in
any response. Availability is reported only as a boolean + a token-free reason
string; each pull step reads the token itself via its own config/env lookup.
"""

from __future__ import annotations

import datetime
import logging
import os
import threading
import time
import uuid
from dataclasses import dataclass

from tradingagents.default_config import DEFAULT_CONFIG

logger = logging.getLogger(__name__)

# -- single-flight guard -----------------------------------------------------
# Held for the full pull->snapshot->reconcile chain so two pulls never hit
# IBKR's Flex rate-limit bucket at once. Manual refreshes acquire it blocking
# (they always eventually run); the scheduler acquires it non-blocking (it
# skips). A process-global threading.Lock, not an asyncio lock, because the
# worker runs on a ThreadPoolExecutor thread, not the event loop.
_REFRESH_GUARD = threading.Lock()


def refresh_in_progress() -> bool:
    """Return ``True`` while the single-flight refresh guard is currently held."""
    return _REFRESH_GUARD.locked()

# -- availability check ------------------------------------------------------


def is_refresh_available() -> tuple[bool, str]:
    """Return (available, reason). Token + at least one query ID must be set.

    The token value itself is never included in the returned reason string.
    """
    token = DEFAULT_CONFIG.get("ibkr_flex_token") or os.environ.get("IBKR_FLEX_TOKEN")
    tcf = DEFAULT_CONFIG.get("ibkr_flex_query_id_tcf") or os.environ.get(
        "IBKR_FLEX_QUERY_ID_TCF"
    )
    activity = DEFAULT_CONFIG.get("ibkr_flex_query_id_activity_daily") or os.environ.get(
        "IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY"
    )
    if not token:
        return False, "IBKR_FLEX_TOKEN not configured"
    if not tcf and not activity:
        return (
            False,
            "No Flex query IDs configured "
            "(IBKR_FLEX_QUERY_ID_TCF or IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY)",
        )
    return True, ""


def has_recent_successful_pull(
    interval_seconds: float, *, now: float | None = None
) -> bool:
    """True if the newest ``status='ok'`` row in ``flex_pulls`` is within the window.

    Read-only. ``pulled_at`` is stored as epoch seconds (REAL). On any DB error
    this returns False (fail-open) so a scheduler tick still attempts a pull
    rather than silently skipping forever.
    """
    from tradingagents.storage import ledger_store

    cutoff = (now if now is not None else time.time()) - interval_seconds
    try:
        with ledger_store.open_db() as conn:
            row = conn.execute(
                "SELECT pulled_at FROM flex_pulls WHERE status = 'ok' "
                "ORDER BY pulled_at DESC LIMIT 1"
            ).fetchone()
    except Exception as exc:
        logger.warning("recent-pull freshness check failed (not skipping): %s", exc)
        return False
    if row is None or row["pulled_at"] is None:
        return False
    try:
        return float(row["pulled_at"]) >= cutoff
    except (TypeError, ValueError):
        return False


# -- in-memory job store -----------------------------------------------------


@dataclass
class RefreshJob:
    """A single refresh job's lifecycle state. Status: queued|running|done|error|skipped."""

    job_id: str
    status: str = "queued"
    error: str | None = None
    created_at: float = 0.0
    completed_at: float | None = None


class RefreshJobStore:
    """In-memory store of refresh jobs. Per-replica, non-persistent by design."""

    def __init__(self) -> None:
        self._jobs: dict[str, RefreshJob] = {}

    def create(self) -> RefreshJob:
        """Create, register, and return a new queued :class:`RefreshJob`."""
        job = RefreshJob(str(uuid.uuid4()), created_at=time.time())
        self._jobs[job.job_id] = job
        return job

    def get(self, job_id: str) -> RefreshJob | None:
        """Return the refresh job for ``job_id``, or ``None`` if unknown."""
        return self._jobs.get(job_id)

    def set_running(self, job_id: str) -> None:
        """Transition ``job_id`` to ``running`` (no-op if unknown)."""
        self._transition(job_id, "running")

    def set_done(self, job_id: str) -> None:
        """Transition ``job_id`` to ``done`` and stamp completion (no-op if unknown)."""
        self._transition(job_id, "done", terminal=True)

    def set_error(self, job_id: str, msg: str) -> None:
        """Transition ``job_id`` to ``error`` with ``msg`` and stamp completion (no-op if unknown)."""
        self._transition(job_id, "error", error=msg, terminal=True)

    def set_skipped(self, job_id: str) -> None:
        """Transition ``job_id`` to ``skipped`` and stamp completion (no-op if unknown)."""
        self._transition(job_id, "skipped", terminal=True)

    def _transition(
        self,
        job_id: str,
        status: str,
        *,
        error: str | None = None,
        terminal: bool = False,
    ) -> None:
        job = self._jobs.get(job_id)
        if job is None:
            return
        job.status = status
        job.error = error
        if terminal:
            job.completed_at = time.time()


# -- module-level store (singleton, accessed from router) --------------------

refresh_job_store = RefreshJobStore()


# -- worker ------------------------------------------------------------------


def run_portfolio_refresh_worker(
    job_id: str,
    store: RefreshJobStore,
    account_id: str | None,
    as_of: str | None,
    *,
    on_conflict: str = "wait",
) -> None:
    """Acquire the single-flight guard, then run the refresh chain on this thread.

    ``on_conflict`` decides what happens when another refresh already holds the
    guard: ``"wait"`` (manual, the default) blocks until it is free so a manual
    refresh always eventually runs; ``"skip"`` (scheduled) records the job as
    skipped and returns without pulling.
    """
    if not _REFRESH_GUARD.acquire(blocking=on_conflict != "skip"):
        store.set_skipped(job_id)
        logger.info("portfolio refresh skipped: another refresh already in progress")
        return
    try:
        _run_refresh_chain(job_id, store, account_id, as_of)
    finally:
        _REFRESH_GUARD.release()


def _run_refresh_chain(
    job_id: str,
    store: RefreshJobStore,
    account_id: str | None,
    as_of: str | None,
) -> None:
    """Runs on a thread. Executes pull -> snapshot -> reconcile.

    Mirrors ``cli/ledger.py`` cmd_refresh: each step is a self-contained
    ``main(argv)`` call that logs through its own logger. The token value is
    never logged or surfaced -- only step return codes and token-free messages.
    """
    from tradingagents.storage import (
        ledger_pull as _pull_mod,
        ledger_reconcile as _rec_mod,
        ledger_snapshot as _snap_mod,
        ledger_store,
    )

    store.set_running(job_id)
    try:
        if as_of is None:
            as_of = datetime.date.today().isoformat()

        # 1. Pull TCF
        tcf_rc = _pull_mod.main(["--kind", "tcf"])
        if tcf_rc != 0:
            raise RuntimeError(f"ledger_pull tcf failed (rc={tcf_rc})")

        # IBKR rate-limit (code 1018): consecutive SendRequest calls within the
        # same token window are rejected. A 5-second pause between pulls is
        # enough for the server-side bucket to reset.
        time.sleep(5)

        # 2. Pull Activity-Daily. This also persists IBKR's authoritative
        # <CashReport> ending-cash snapshot: write_pull_result upserts the
        # parsed section into cash_report_snapshot (no extra IBKR query), and
        # that snapshot is what build_cycle_context reads for the cash balance.
        activity_rc = _pull_mod.main(["--kind", "activity-daily"])
        if activity_rc != 0:
            raise RuntimeError(f"ledger_pull activity-daily failed (rc={activity_rc})")

        # Optional analytics refresh. This query is deliberately not required
        # for holdings refresh so a configuration issue cannot make the current
        # portfolio unavailable.
        performance_qid = DEFAULT_CONFIG.get(
            "ibkr_flex_query_id_performance_history"
        ) or os.environ.get("IBKR_FLEX_QUERY_ID_PERFORMANCE_HISTORY")
        if performance_qid:
            time.sleep(5)
            performance_rc = _pull_mod.main(["--kind", "performance-history"])
            if performance_rc != 0:
                logger.warning(
                    "performance-history pull failed (rc=%s); continuing holdings refresh",
                    performance_rc,
                )

        # 3. Resolve account_id if not passed
        if not account_id:
            try:
                with ledger_store.open_db() as conn:
                    row = conn.execute(
                        "SELECT account_id FROM ledger_trades "
                        "GROUP BY account_id ORDER BY COUNT(*) DESC LIMIT 1"
                    ).fetchone()
                account_id = row["account_id"] if row else None
            except Exception as exc:
                logger.warning("account_id DB inference failed: %s", exc)
        if not account_id:
            raise RuntimeError("account_id unresolvable -- run a Flex pull first")

        # 4. Snapshot
        snap_rc = _snap_mod.main(["--account", account_id, "--as-of", as_of])
        if snap_rc != 0:
            raise RuntimeError(f"ledger_snapshot failed (rc={snap_rc})")

        # 5. Find latest activity pull run_id.
        # NOTE: flex_pulls.status is 'ok' on success (see FlexPullResult.status
        # default + the parsers), which is what cli.ledger._latest_activity_pull_run_id
        # matches on -- NOT 'SUCCESS'. Using the wrong literal here silently skips
        # reconcile forever.
        daily_qid_raw = DEFAULT_CONFIG.get(
            "ibkr_flex_query_id_activity_daily"
        ) or os.environ.get("IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY")
        try:
            daily_qid = int(daily_qid_raw) if daily_qid_raw else None
        except ValueError:
            daily_qid = None

        run_id: str | None = None
        try:
            with ledger_store.open_db() as conn:
                q = "SELECT run_id FROM flex_pulls WHERE status = 'ok'"
                params: list = []
                if daily_qid is not None:
                    q += " AND query_id = ?"
                    params.append(daily_qid)
                else:
                    q += " AND query_id != 0"
                q += " ORDER BY pulled_at DESC LIMIT 1"
                row = conn.execute(q, params).fetchone()
                run_id = row["run_id"] if row else None
        except Exception as e:
            logger.warning("Could not find latest activity pull run_id: %s", e)

        # 6. Reconcile (skip gracefully if no activity pull found)
        if run_id:
            rec_rc = _rec_mod.main(
                [
                    "--account",
                    account_id,
                    "--as-of",
                    as_of,
                    "--from-pull",
                    run_id,
                ]
            )
            if rec_rc != 0:
                # Drift (rc=1) is a legitimate reconciliation signal, not an
                # error: the snapshot already succeeded, so the job completes and
                # the payload surfaces reconciled=False (unreconciled banner).
                logger.warning(
                    "reconcile reported drift (rc=%s); positions still updated, "
                    "marked unreconciled",
                    rec_rc,
                )
        else:
            logger.warning("No activity pull run_id found -- skipping reconcile step")

        store.set_done(job_id)

    except Exception as exc:
        msg = f"{type(exc).__name__}: {exc}"
        logger.exception("Portfolio refresh worker failed: %s", msg)
        store.set_error(job_id, msg)
