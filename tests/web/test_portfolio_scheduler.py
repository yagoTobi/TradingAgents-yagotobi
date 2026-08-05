"""Tests for the scheduled background portfolio refresh (cockpit-ux-repair T19).

Every test runs with mocked time and a mocked/no-op worker chain -- no live IBKR
Flex call and (except the freshness-DB tests, which hit a temp SQLite) no I/O.
Coroutines are driven directly with ``asyncio.run`` so no pytest-asyncio plugin
is required. The scheduled worker path is exercised through a real
``ThreadPoolExecutor`` (via ``run_in_executor``) with the worker function itself
patched, so the coordination logic is real while the pull is not.
"""

from __future__ import annotations

import asyncio
import logging
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from tradingagents.storage import ledger_store
from web.backend import portfolio_refresh as pr, portfolio_scheduler as ps


class _StopLoop(Exception):
    """Sentinel raised from the patched sleep to break the otherwise-infinite loop."""


@pytest.fixture()
def executor():
    ex = ThreadPoolExecutor(max_workers=1)
    try:
        yield ex
    finally:
        ex.shutdown(wait=False)


def _due_conditions(monkeypatch):
    monkeypatch.setattr(ps, "is_refresh_available", lambda: (True, ""))
    monkeypatch.setattr(ps, "has_recent_successful_pull", lambda interval: False)
    monkeypatch.setattr(ps, "refresh_in_progress", lambda: False)


# ---------- get_refresh_interval_seconds ----------


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw,expected",
    [
        (None, None),
        ("", None),
        ("   ", None),
        ("abc", None),
        ("0", None),
        ("-5", None),
        ("300", 300.0),
        ("21600", 21600.0),
    ],
)
def test_get_refresh_interval_seconds(monkeypatch, raw, expected):
    if raw is None:
        monkeypatch.delenv(ps.INTERVAL_ENV_VAR, raising=False)
    else:
        monkeypatch.setenv(ps.INTERVAL_ENV_VAR, raw)
    assert ps.get_refresh_interval_seconds() == expected


# ---------- one tick: trigger vs the three skips ----------


@pytest.mark.unit
def test_tick_triggers_worker_once_when_due(monkeypatch, executor):
    _due_conditions(monkeypatch)
    calls = []
    monkeypatch.setattr(
        ps, "run_portfolio_refresh_worker", lambda *a, **k: calls.append(k.get("on_conflict"))
    )

    result = asyncio.run(ps.run_scheduled_refresh_once(executor, 300.0))

    assert result == "triggered"
    assert calls == ["skip"]


@pytest.mark.unit
def test_tick_skips_when_refresh_already_running(monkeypatch, executor):
    monkeypatch.setattr(ps, "is_refresh_available", lambda: (True, ""))
    monkeypatch.setattr(ps, "has_recent_successful_pull", lambda interval: False)
    called = []
    monkeypatch.setattr(ps, "run_portfolio_refresh_worker", lambda *a, **k: called.append(1))

    assert pr._REFRESH_GUARD.acquire(blocking=False)
    try:
        result = asyncio.run(ps.run_scheduled_refresh_once(executor, 300.0))
    finally:
        pr._REFRESH_GUARD.release()

    assert result == "skipped-inflight"
    assert called == []


@pytest.mark.unit
def test_tick_skips_when_recent_successful_pull(monkeypatch, executor):
    monkeypatch.setattr(ps, "is_refresh_available", lambda: (True, ""))
    monkeypatch.setattr(ps, "has_recent_successful_pull", lambda interval: True)
    monkeypatch.setattr(ps, "refresh_in_progress", lambda: False)
    called = []
    monkeypatch.setattr(ps, "run_portfolio_refresh_worker", lambda *a, **k: called.append(1))

    result = asyncio.run(ps.run_scheduled_refresh_once(executor, 300.0))

    assert result == "skipped-fresh"
    assert called == []


@pytest.mark.unit
def test_tick_skips_when_flex_unavailable(monkeypatch, executor):
    monkeypatch.setattr(ps, "is_refresh_available", lambda: (False, "IBKR_FLEX_TOKEN not configured"))
    called = []
    monkeypatch.setattr(ps, "run_portfolio_refresh_worker", lambda *a, **k: called.append(1))

    result = asyncio.run(ps.run_scheduled_refresh_once(executor, 300.0))

    assert result == "skipped-unavailable"
    assert called == []


# ---------- the loop: cadence + resilience ----------


@pytest.mark.unit
def test_loop_triggers_once_per_interval(monkeypatch, executor):
    _due_conditions(monkeypatch)
    worker_calls = []
    monkeypatch.setattr(
        ps, "run_portfolio_refresh_worker", lambda *a, **k: worker_calls.append(k.get("on_conflict"))
    )

    sleeps = []

    async def fake_sleep(secs):
        sleeps.append(secs)
        if len(sleeps) >= 2:
            raise _StopLoop

    monkeypatch.setattr(ps.asyncio, "sleep", fake_sleep)

    with pytest.raises(_StopLoop):
        asyncio.run(ps.scheduled_refresh_loop(executor, 300.0))

    assert worker_calls == ["skip", "skip"]
    assert sleeps == [300.0, 300.0]


@pytest.mark.unit
def test_loop_survives_and_logs_failing_pull(monkeypatch, executor, caplog):
    _due_conditions(monkeypatch)
    worker_calls = []

    def exploding_worker(*a, **k):
        worker_calls.append(1)
        raise RuntimeError("pull exploded")

    monkeypatch.setattr(ps, "run_portfolio_refresh_worker", exploding_worker)

    sleeps = []

    async def fake_sleep(secs):
        sleeps.append(secs)
        if len(sleeps) >= 2:
            raise _StopLoop

    monkeypatch.setattr(ps.asyncio, "sleep", fake_sleep)

    with caplog.at_level(logging.ERROR, logger="web.backend.portfolio_scheduler"), pytest.raises(
        _StopLoop
    ):
        asyncio.run(ps.scheduled_refresh_loop(executor, 300.0))

    assert len(worker_calls) == 2
    assert "scheduled portfolio refresh tick failed" in caplog.text


# ---------- start_scheduled_refresh gates (off unless enabled) ----------


@pytest.mark.unit
def test_scheduler_off_when_interval_unset(monkeypatch):
    monkeypatch.delenv(ps.INTERVAL_ENV_VAR, raising=False)
    app = SimpleNamespace(state=SimpleNamespace(portfolio_executor=None))
    assert ps.start_scheduled_refresh(app) is None


@pytest.mark.unit
def test_scheduler_off_in_cloud_mode(monkeypatch):
    monkeypatch.setenv(ps.INTERVAL_ENV_VAR, "300")
    monkeypatch.setattr(ps, "is_cloud_mode", lambda: True)
    app = SimpleNamespace(state=SimpleNamespace(portfolio_executor=None))
    assert ps.start_scheduled_refresh(app) is None


# ---------- has_recent_successful_pull against a real ledger DB ----------


def _insert_pull(conn, run_id, pulled_at, *, status="ok", query_id=123):
    conn.execute(
        "INSERT INTO flex_pulls (run_id, query_id, pulled_at, xml_path, xml_sha256, status) "
        "VALUES (?, ?, ?, ?, ?, ?)",
        (run_id, query_id, pulled_at, "/tmp/x.xml", "deadbeef", status),
    )


@pytest.mark.unit
def test_recent_pull_true_when_within_window(monkeypatch, tmp_path):
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "ledger.db"))
    now = time.time()
    with ledger_store.open_db() as conn:
        _insert_pull(conn, "r1", now - 100)
    assert pr.has_recent_successful_pull(3600, now=now) is True


@pytest.mark.unit
def test_recent_pull_false_when_stale(monkeypatch, tmp_path):
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "ledger.db"))
    now = time.time()
    with ledger_store.open_db() as conn:
        _insert_pull(conn, "r1", now - 10_000)
    assert pr.has_recent_successful_pull(3600, now=now) is False


@pytest.mark.unit
def test_recent_pull_ignores_non_ok_status(monkeypatch, tmp_path):
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "ledger.db"))
    now = time.time()
    with ledger_store.open_db() as conn:
        _insert_pull(conn, "r1", now - 10, status="error")
    assert pr.has_recent_successful_pull(3600, now=now) is False


@pytest.mark.unit
def test_recent_pull_false_when_no_pulls(monkeypatch, tmp_path):
    monkeypatch.setenv("TRADINGAGENTS_LEDGER_DB_PATH", str(tmp_path / "ledger.db"))
    with ledger_store.open_db() as conn:
        assert conn is not None
    assert pr.has_recent_successful_pull(3600) is False
