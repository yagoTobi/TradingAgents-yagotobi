"""Unit tests for tradingagents/cycle/prices.py — PriceCache memoization,
asset-class gating, warning-not-raise behavior, and date-keyed cache.

Wave 0: stubs. Wave 1: implementation in Task 2 (this revision) fills bodies.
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
    from tradingagents.cycle import prices as prices_mod
    calls: list[tuple[str, str]] = []
    def fake_load(symbol, curr_date):
        calls.append((symbol, curr_date))
        return _ohlcv(100.0, curr_date)
    monkeypatch.setattr(prices_mod, "load_ohlcv", fake_load)

    cache = prices_mod.PriceCache(as_of_date="2026-05-15")
    first = cache.get("AAPL", "STK")
    second = cache.get("AAPL", "STK")
    third = cache.get("aapl", "STK")  # case-insensitive key
    assert first == 100.0
    assert second == 100.0
    assert third == 100.0
    assert calls == [("AAPL", "2026-05-15")]


@pytest.mark.unit
def test_warning_on_missing(monkeypatch, caplog):
    from tradingagents.cycle import prices as prices_mod
    def empty_load(symbol, curr_date):
        return pd.DataFrame()  # empty frame
    monkeypatch.setattr(prices_mod, "load_ohlcv", empty_load)

    cache = prices_mod.PriceCache(as_of_date="2026-05-15")
    with caplog.at_level(logging.WARNING, logger="tradingagents.cycle.prices"):
        result = cache.get("ACWE", "ETF")
    assert result is None
    assert "ACWE" in caplog.text


@pytest.mark.unit
def test_failure_logs_warning(monkeypatch, caplog):
    from tradingagents.cycle import prices as prices_mod
    def boom(symbol, curr_date):
        raise RuntimeError("yfinance dead")
    monkeypatch.setattr(prices_mod, "load_ohlcv", boom)

    cache = prices_mod.PriceCache(as_of_date="2026-05-15")
    with caplog.at_level(logging.WARNING, logger="tradingagents.cycle.prices"):
        result = cache.get("AAPL", "STK")
    assert result is None
    assert "AAPL" in caplog.text
    assert "yfinance" in caplog.text


@pytest.mark.unit
def test_cache_key_includes_date(monkeypatch):
    from tradingagents.cycle import prices as prices_mod
    calls: list[tuple[str, str]] = []
    def fake_load(symbol, curr_date):
        calls.append((symbol, curr_date))
        return _ohlcv(100.0, curr_date)
    monkeypatch.setattr(prices_mod, "load_ohlcv", fake_load)

    cache_a = prices_mod.PriceCache(as_of_date="2026-05-15")
    cache_b = prices_mod.PriceCache(as_of_date="2026-05-16")
    cache_a.get("AAPL", "STK")
    cache_b.get("AAPL", "STK")
    # Different as_of_date keys → distinct fetches
    assert calls == [("AAPL", "2026-05-15"), ("AAPL", "2026-05-16")]


@pytest.mark.unit
def test_asset_class_filter(monkeypatch):
    from tradingagents.cycle import prices as prices_mod
    calls: list[tuple[str, str]] = []
    def fake_load(symbol, curr_date):
        calls.append((symbol, curr_date))
        return _ohlcv(100.0, curr_date)
    monkeypatch.setattr(prices_mod, "load_ohlcv", fake_load)

    cache = prices_mod.PriceCache(as_of_date="2026-05-15")
    # FUND, OPT, FX, CASH all return None without invoking load_ohlcv
    assert cache.get("MAGAL", "FUND") is None
    assert cache.get("AAPL", "OPT") is None
    assert cache.get("EURUSD", "FX") is None
    assert calls == []


@pytest.mark.unit
def test_coverage_pct(monkeypatch):
    from tradingagents.cycle import prices as prices_mod
    responses = {"A": 100.0, "B": 200.0}
    def fake_load(symbol, curr_date):
        if symbol in responses:
            return _ohlcv(responses[symbol], curr_date)
        return pd.DataFrame()  # empty → None
    monkeypatch.setattr(prices_mod, "load_ohlcv", fake_load)

    cache = prices_mod.PriceCache(as_of_date="2026-05-15")
    cache.get("A", "STK")
    cache.get("B", "STK")
    cache.get("C", "STK")  # missing
    # 2 of 3 priced
    assert abs(cache.coverage_pct(["A", "B", "C"]) - 66.6666) < 0.01
    # Empty input → 0.0 not divide-by-zero
    assert cache.coverage_pct([]) == 0.0


@pytest.mark.unit
def test_missing_symbols_tracking(monkeypatch):
    from tradingagents.cycle import prices as prices_mod
    def empty_load(symbol, curr_date):
        return pd.DataFrame()
    monkeypatch.setattr(prices_mod, "load_ohlcv", empty_load)

    cache = prices_mod.PriceCache(as_of_date="2026-05-15")
    cache.get("AAPL", "STK")
    cache.get("AAPL", "STK")  # idempotent — should not duplicate in _missing
    cache.get("MSFT", "STK")
    missing = cache.missing_symbols()
    assert missing == ["AAPL", "MSFT"]  # insertion order preserved, deduped
