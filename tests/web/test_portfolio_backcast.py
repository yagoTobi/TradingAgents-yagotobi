from __future__ import annotations

import math

import pandas as pd

from web.backend.portfolio_backcast import (
    _drawdown_statistics,
    calculate_current_weight_backcast,
)
from web.backend.portfolio_market_data import _normalise_download_frame


def _points(*rows: tuple[str, float]) -> list[dict]:
    return [{"date": day, "adjusted_close": value} for day, value in rows]


def test_backcast_converts_local_returns_to_eur_and_keeps_cash_flat():
    result = calculate_current_weight_backcast(
        [
            {
                "symbol": "EURCO",
                "ticker": "EURCO",
                "currency": "EUR",
                "weight": 0.45,
            },
            {
                "symbol": "USCO",
                "ticker": "USCO",
                "currency": "USD",
                "weight": 0.45,
            },
        ],
        {
            "EURCO": _points(("2023-01-01", 100), ("2026-01-01", 120)),
            "USCO": _points(("2023-01-01", 100), ("2026-01-01", 150)),
        },
        {
            "USD": _points(("2023-01-01", 1.0), ("2026-01-01", 1.25)),
        },
        requested_from="2023-01-01",
        requested_to="2026-01-01",
        cash_weight=0.1,
    )

    assert result["available"] is True
    # Both invested sleeves return 20% in EUR; 10% cash remains flat.
    assert math.isclose(result["total_return"], 0.18, rel_tol=1e-9)
    assert result["invested_coverage_weight"] == 1


def test_partial_backcast_is_returned_without_redistributing_excluded_weight():
    result = calculate_current_weight_backcast(
        [
            {
                "symbol": "A",
                "ticker": "A",
                "currency": "EUR",
                "weight": 0.6,
            },
            {
                "symbol": "B",
                "ticker": "B",
                "currency": "EUR",
                "weight": 0.4,
                "isin": "B-ISIN",
            },
        ],
        {
            "A": _points(("2023-01-01", 100), ("2026-01-01", 130)),
            "B": _points(("2025-01-01", 100), ("2026-01-01", 110)),
        },
        {},
        requested_from="2023-01-01",
        requested_to="2026-01-01",
    )

    assert result["available"] is True
    assert result["coverage_weight"] == 0.6
    assert result["excluded_weight"] == 0.4
    assert result["coverage_grade"] == "non-decision-grade"
    assert result["series"][0]["value"] == 100
    assert math.isclose(result["series"][-1]["value"], 130)
    assert result["excluded"][0] == {
        "symbol": "B",
        "isin": "B-ISIN",
        "attempted_ticker": "B",
        "currency": "EUR",
        "weight": 0.4,
        "failure_reason": (
            "exact share class has no adjusted-price/FX observation "
            "at the requested three-year start or end"
        ),
    }


def test_benchmarks_align_to_portfolio_calendar_and_calculate_relative_risk():
    benchmark = {
        "mapping_key": "BENCH:MSCI_WORLD_NET_TR",
        "display_name": "MSCI World Net Total Return",
        "ticker": "WORLD",
        "price_currency": "EUR",
        "source": "test",
    }
    result = calculate_current_weight_backcast(
        [
            {
                "symbol": "A",
                "ticker": "A",
                "currency": "EUR",
                "weight": 1.0,
            }
        ],
        {
            "A": _points(
                ("2023-01-01", 100),
                ("2024-01-01", 110),
                ("2025-01-01", 105),
                ("2026-01-01", 125),
            )
        },
        {},
        requested_from="2023-01-01",
        requested_to="2026-01-01",
        benchmarks=[benchmark],
        benchmark_histories={
            benchmark["mapping_key"]: _points(
                ("2023-01-01", 200),
                ("2024-01-01", 220),
                ("2025-01-01", 210),
                ("2026-01-01", 240),
            )
        },
    )

    relative = result["benchmarks"][0]
    assert [row["date"] for row in relative["series"]] == [
        row["date"] for row in result["series"]
    ]
    assert relative["role"] == "primary"
    assert relative["observations"] == 3
    assert relative["correlation"] is not None
    assert relative["beta"] is not None
    assert relative["tracking_error"] is not None
    assert relative["excess_return"] is not None


def test_adjusted_close_is_preferred_over_unadjusted_close():
    frame = pd.DataFrame(
        {
            "Date": pd.to_datetime(["2025-01-01", "2025-01-02"]),
            "Close": [100.0, 50.0],
            "Adj Close": [50.0, 50.0],
        }
    ).set_index("Date")

    normalized = _normalise_download_frame(frame)

    assert normalized["AdjustedClose"].tolist() == [50.0, 50.0]


def test_drawdown_calculates_peak_trough_and_recovery_period():
    result = _drawdown_statistics(
        [
            {"date": "2025-01-01", "value": 100},
            {"date": "2025-01-02", "value": 120},
            {"date": "2025-01-03", "value": 90},
            {"date": "2025-01-08", "value": 121},
        ]
    )

    assert result["max_drawdown"] == -0.25
    assert result["peak_date"] == "2025-01-02"
    assert result["trough_date"] == "2025-01-03"
    assert result["recovery_date"] == "2025-01-08"
    assert result["recovery_days"] == 5
    assert result["recovered"] is True
