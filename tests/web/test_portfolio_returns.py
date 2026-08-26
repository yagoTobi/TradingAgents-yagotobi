"""Tests for trailing price returns (cockpit task-21): compute_returns,
single/batch helpers, and the GET/POST API routes.

Fully synthetic/mocked series — no live yfinance. Unit tests feed
``compute_returns`` hand-built daily series; the single-fetch test patches
``portfolio_returns.fetch_price_history`` (a module-level name) and counts calls;
endpoint tests mirror test_portfolio_history's fresh-executor ``client`` fixture
and patch the router's ``compute_returns_for_ticker`` name directly.
"""

from __future__ import annotations

import datetime
import time

import pytest

from web.backend import portfolio as portfolio_mod, portfolio_returns as pr


def _bdays(start: datetime.date, end: datetime.date) -> list[datetime.date]:
    days, day = [], start
    while day <= end:
        if day.weekday() < 5:
            days.append(day)
        day += datetime.timedelta(days=1)
    return days


@pytest.fixture(autouse=True)
def _clear_history_cache():
    portfolio_mod._HISTORY_CACHE.clear()
    yield
    portfolio_mod._HISTORY_CACHE.clear()


def test_months_before_clamps_and_shifts():
    assert pr._months_before(datetime.date(2024, 3, 31), 1) == datetime.date(2024, 2, 29)
    assert pr._months_before(datetime.date(2026, 1, 15), 60) == datetime.date(2021, 1, 15)
    assert pr._months_before(datetime.date(2026, 3, 10), 3) == datetime.date(2025, 12, 10)


def test_all_windows_computed_to_tolerance_on_long_series():
    days = _bdays(datetime.date(2019, 1, 1), datetime.date(2026, 8, 5))
    growth = 1.0007
    closes = [100.0 * (growth**i) for i in range(len(days))]
    points = [{"date": d.isoformat(), "close": c} for d, c in zip(days, closes, strict=True)]

    result = pr.compute_returns(points, ticker="LONG")

    assert result["ticker"] == "LONG"
    assert result["as_of"] == "2026-08-05"
    assert result["latest_close"] == pytest.approx(round(closes[-1], 4), abs=1e-4)

    for key, rows_back in (("5d", 5), ("2w", 10)):
        expected = (closes[-1] / closes[-1 - rows_back] - 1.0) * 100.0
        assert result["windows"][key]["pct"] == pytest.approx(expected, abs=1e-6)
        assert result["windows"][key]["start_date"] == days[-1 - rows_back].isoformat()

    for key, months in (("1m", 1), ("3m", 3), ("6m", 6), ("1y", 12), ("3y", 36), ("5y", 60)):
        target = pr._months_before(days[-1], months)
        anchor_idx = max(i for i, d in enumerate(days) if d <= target)
        expected = (closes[-1] / closes[anchor_idx] - 1.0) * 100.0
        window = result["windows"][key]
        assert window is not None, key
        assert window["start_date"] == days[anchor_idx].isoformat()
        assert window["pct"] == pytest.approx(expected, abs=1e-6)

    prior_year_idx = max(
        i for i, day in enumerate(days) if day <= datetime.date(2025, 12, 31)
    )
    expected_ytd = (closes[-1] / closes[prior_year_idx] - 1.0) * 100.0
    assert result["windows"]["ytd"]["start_date"] == days[prior_year_idx].isoformat()
    assert result["windows"]["ytd"]["pct"] == pytest.approx(expected_ytd, abs=1e-6)


def test_calendar_anchor_falls_back_across_weekend_then_holiday():
    days = _bdays(datetime.date(2026, 6, 24), datetime.date(2026, 8, 5))
    points = [{"date": d.isoformat(), "close": 100.0 + i} for i, d in enumerate(days)]

    result = pr.compute_returns(points)
    # 1M target 2026-07-05 is a Sunday -> nearest trading day at/before is Fri 07-03.
    assert result["windows"]["1m"]["start_date"] == "2026-07-03"

    # Drop that Friday (simulating a holiday) -> fall back further to Thu 07-02.
    with_holiday = [p for p in points if p["date"] != "2026-07-03"]
    holiday_result = pr.compute_returns(with_holiday)
    assert holiday_result["windows"]["1m"]["start_date"] == "2026-07-02"


def test_windows_before_available_history_are_null_not_zero():
    days = _bdays(datetime.date(2026, 6, 24), datetime.date(2026, 8, 5))
    points = [{"date": d.isoformat(), "close": 100.0 + i} for i, d in enumerate(days)]

    result = pr.compute_returns(points, ticker="SHORT")

    assert result["windows"]["5d"] is not None
    assert result["windows"]["2w"] is not None
    assert result["windows"]["1m"] is not None
    for key in ("3m", "6m", "ytd", "1y", "3y", "5y"):
        assert result["windows"][key] is None, key


def test_two_year_old_etf_populates_1y_but_nulls_3y_and_5y():
    days = _bdays(datetime.date(2024, 8, 5), datetime.date(2026, 8, 5))
    points = [{"date": d.isoformat(), "close": 50.0 + 0.01 * i} for i, d in enumerate(days)]

    result = pr.compute_returns(points, ticker="NEWETF")

    for key in ("5d", "2w", "1m", "3m", "6m", "1y"):
        assert result["windows"][key] is not None, key
    assert result["windows"]["3y"] is None
    assert result["windows"]["5y"] is None


def test_empty_series_yields_all_null_shape():
    result = pr.compute_returns([], ticker="X")

    assert result == {
        "ticker": "X",
        "as_of": None,
        "latest_close": None,
        "windows": dict.fromkeys(pr.WINDOW_KEYS),
    }


def test_unsorted_and_malformed_points_are_normalised():
    points = [
        {"date": "2026-08-05", "close": 110.0},
        {"date": "2026-07-29", "close": 100.0},
        {"date": "bad-date", "close": 5.0},
        {"date": "2026-08-01", "close": float("nan")},
        {"date": "2026-07-30", "close": "oops"},
        {"date": "2026-07-31", "close": 105.0},
    ]

    result = pr.compute_returns(points)

    assert result["as_of"] == "2026-08-05"
    assert result["latest_close"] == 110.0


def test_ytd_uses_prior_year_close_and_requires_prior_year_history():
    points = [
        {"date": "2025-12-30", "close": 100.0},
        {"date": "2025-12-31", "close": 105.0},
        {"date": "2026-01-02", "close": 110.0},
        {"date": "2026-08-05", "close": 126.0},
    ]

    result = pr.compute_returns(points)

    assert result["windows"]["ytd"] == {
        "pct": 20.0,
        "start_date": "2025-12-31",
        "start_close": 105.0,
    }
    assert pr.compute_returns(points[2:])["windows"]["ytd"] is None


def test_single_fetch_backs_all_nine_windows(monkeypatch):
    days = _bdays(datetime.date(2019, 1, 1), datetime.date(2026, 8, 5))
    points = [{"date": d.isoformat(), "close": 100.0 + i} for i, d in enumerate(days)]
    calls: list[tuple] = []

    def fake_fetch(ticker, from_date, isin=None):
        calls.append((ticker, from_date, isin))
        return points

    monkeypatch.setattr(pr, "fetch_price_history", fake_fetch)

    result = pr.compute_returns_for_ticker("VWCE.DE", isin="IE00BK5BQT80")

    assert len(calls) == 1
    assert calls[0][0] == "VWCE.DE"
    assert calls[0][2] == "IE00BK5BQT80"
    fetch_from = datetime.date.fromisoformat(calls[0][1])
    assert fetch_from <= datetime.date.today() - datetime.timedelta(days=5 * 365)
    assert set(result["windows"].keys()) == set(pr.WINDOW_KEYS)
    assert result["windows"]["5y"] is not None


def test_batch_preserves_keys_and_isolates_instrument_errors(monkeypatch):
    def fake_compute(ticker, isin=None):
        if ticker == "BROKEN":
            raise RuntimeError("history unavailable")
        return _stub_returns(ticker)

    monkeypatch.setattr(pr, "compute_returns_for_ticker", fake_compute)

    result = pr.compute_returns_batch(
        [
            {"key": "SYM:AAPL", "ticker": "AAPL", "isin": None},
            {"key": "SYM:BROKEN", "ticker": "BROKEN", "isin": "XX000"},
        ]
    )

    assert [item["key"] for item in result["items"]] == ["SYM:AAPL", "SYM:BROKEN"]
    assert result["items"][0]["ticker"] == "AAPL"
    assert all(value is None for value in result["items"][1]["windows"].values())


def _stub_returns(ticker):
    return {
        "ticker": ticker,
        "as_of": "2026-08-05",
        "latest_close": 1.0,
        "windows": dict.fromkeys(pr.WINDOW_KEYS),
    }


def test_returns_endpoint_200(client, monkeypatch):
    monkeypatch.setattr(
        "web.backend.router_portfolio.compute_returns_for_ticker",
        lambda ticker, isin=None: _stub_returns(ticker),
    )

    resp = client.get("/api/portfolio/returns?ticker=AAPL")

    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert set(body["windows"].keys()) == set(pr.WINDOW_KEYS)


def test_returns_endpoint_never_500_on_error(client, monkeypatch):
    def _raise(ticker, isin=None):
        raise RuntimeError("worker boom")

    monkeypatch.setattr("web.backend.router_portfolio.compute_returns_for_ticker", _raise)

    resp = client.get("/api/portfolio/returns?ticker=AAPL")

    assert resp.status_code == 200
    assert all(v is None for v in resp.json()["windows"].values())


def test_returns_endpoint_timeout_yields_null(client, monkeypatch):
    monkeypatch.setattr("web.backend.router_portfolio.PORTFOLIO_FETCH_TIMEOUT_S", 0.2)

    def _slow(ticker, isin=None):
        time.sleep(2.0)
        return _stub_returns(ticker)

    monkeypatch.setattr("web.backend.router_portfolio.compute_returns_for_ticker", _slow)

    resp = client.get("/api/portfolio/returns?ticker=AAPL")

    assert resp.status_code == 200
    body = resp.json()
    assert body["ticker"] == "AAPL"
    assert all(v is None for v in body["windows"].values())


def test_returns_batch_endpoint_200(client, monkeypatch):
    monkeypatch.setattr(
        "web.backend.router_portfolio.compute_returns_batch",
        lambda instruments: {
            "items": [
                {"key": item["key"], **_stub_returns(item["ticker"])}
                for item in instruments
            ]
        },
    )

    resp = client.post(
        "/api/portfolio/returns/batch",
        json={
            "instruments": [
                {"key": "SYM:AAPL", "ticker": "AAPL"},
                {"key": "ISIN:IE00BK5BQT80", "ticker": "VWCE.DE", "isin": "IE00BK5BQT80"},
            ]
        },
    )

    assert resp.status_code == 200
    body = resp.json()
    assert [item["key"] for item in body["items"]] == [
        "SYM:AAPL",
        "ISIN:IE00BK5BQT80",
    ]
    assert body["items"][1]["ticker"] == "VWCE.DE"


def test_returns_batch_endpoint_timeout_yields_keyed_nulls(client, monkeypatch):
    monkeypatch.setattr("web.backend.router_portfolio.PORTFOLIO_FETCH_TIMEOUT_S", 0.05)

    def _slow(instruments):
        time.sleep(1.0)
        return {"items": []}

    monkeypatch.setattr("web.backend.router_portfolio.compute_returns_batch", _slow)

    resp = client.post(
        "/api/portfolio/returns/batch",
        json={"instruments": [{"key": "SYM:AAPL", "ticker": "AAPL"}]},
    )

    assert resp.status_code == 200
    item = resp.json()["items"][0]
    assert item["key"] == "SYM:AAPL"
    assert all(value is None for value in item["windows"].values())
