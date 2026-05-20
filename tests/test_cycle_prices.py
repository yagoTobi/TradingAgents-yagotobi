"""Unit tests for tradingagents/cycle/prices.py — PriceCache memoization,
asset-class gating, warning-not-raise behavior, and date-keyed cache.

Wave 0: stubs (this file). Wave 1: implementation in Task 2 fills bodies.
"""
from __future__ import annotations

import logging

import pandas as pd
import pytest


def _ohlcv(close: float, as_of: str = "2026-05-15") -> pd.DataFrame:
    """Minimal DataFrame matching load_ohlcv() output shape (Date + Close)."""
    return pd.DataFrame({"Date": [pd.Timestamp(as_of)], "Close": [close]})


@pytest.mark.unit
def test_memoization_one_fetch_per_key(monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 Task 2 implements")


@pytest.mark.unit
def test_warning_on_missing(monkeypatch, caplog):
    pytest.fail("Wave 0 stub — Wave 1 Task 2 implements")


@pytest.mark.unit
def test_failure_logs_warning(monkeypatch, caplog):
    pytest.fail("Wave 0 stub — Wave 1 Task 2 implements")


@pytest.mark.unit
def test_cache_key_includes_date(monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 Task 2 implements")


@pytest.mark.unit
def test_asset_class_filter(monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 Task 2 implements")


@pytest.mark.unit
def test_coverage_pct(monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 Task 2 implements")


@pytest.mark.unit
def test_missing_symbols_tracking(monkeypatch):
    pytest.fail("Wave 0 stub — Wave 1 Task 2 implements")
