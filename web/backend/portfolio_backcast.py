"""Deterministic EUR current-holdings backcast with explicit partial coverage."""

from __future__ import annotations

import bisect
import math
import statistics
import time
from datetime import date, timedelta
from typing import Callable

from tradingagents.storage import ledger_store

from .portfolio import map_analyst_ticker
from .portfolio_market_data import (
    download_adjusted_series,
    get_or_refresh_series,
    seed_identifier_mappings,
)

BACKCAST_YEARS = 3
ASOF_TOLERANCE_DAYS = 7
ANNUAL_TRADING_DAYS = 252
BENCHMARK_KEYS = (
    "BENCH:MSCI_WORLD_NET_TR",
    "BENCH:STOXX_EUROPE_600_TR",
    "BENCH:SP500_TR",
    "BENCH:SP500_EQUAL_WEIGHT_TR",
)
PRIMARY_BENCHMARK_KEY = BENCHMARK_KEYS[0]

SeriesLoader = Callable[[dict, str, str], list[dict]]


def _indexed(
    points: list[dict],
    *,
    value_key: str = "adjusted_close",
) -> tuple[list[str], list[float]]:
    ordered = sorted(
        (
            str(row["date"]),
            float(row.get(value_key, row.get("close"))),
        )
        for row in points
        if row.get("date")
        and row.get(value_key, row.get("close")) not in (None, 0)
    )
    return [row[0] for row in ordered], [row[1] for row in ordered]


def _asof(
    dates: list[str],
    values: list[float],
    day: str,
    *,
    tolerance_days: int | None = None,
) -> float | None:
    index = bisect.bisect_right(dates, day) - 1
    if index < 0:
        return None
    if tolerance_days is not None:
        age = (date.fromisoformat(day) - date.fromisoformat(dates[index])).days
        if age > tolerance_days:
            return None
    return values[index]


def _first_on_or_after(dates: list[str], day: str) -> str | None:
    index = bisect.bisect_left(dates, day)
    return dates[index] if index < len(dates) else None


def _to_eur_index(
    points: list[dict],
    *,
    price_currency: str,
    fx_points: list[dict],
) -> tuple[list[str], list[float]]:
    dates, prices = _indexed(points)
    if price_currency == "EUR":
        return dates, prices
    fx_dates, fx_values = _indexed(fx_points)
    converted_dates: list[str] = []
    converted_values: list[float] = []
    for day, local_price in zip(dates, prices):
        # EURUSD=X is quoted as units of USD per EUR. Dividing a USD price by
        # that quote converts the asset value into EUR.
        fx = _asof(
            fx_dates,
            fx_values,
            day,
            tolerance_days=ASOF_TOLERANCE_DAYS,
        )
        if fx in (None, 0):
            continue
        converted_dates.append(day)
        converted_values.append(local_price / fx)
    return converted_dates, converted_values


def _daily_returns(series: list[dict]) -> list[dict]:
    returns = []
    for previous, current in zip(series, series[1:]):
        start = float(previous["value"])
        end = float(current["value"])
        if start == 0:
            continue
        returns.append({"date": current["date"], "return": end / start - 1.0})
    return returns


def _drawdown_statistics(series: list[dict]) -> dict:
    if not series:
        return {
            "max_drawdown": None,
            "peak_date": None,
            "trough_date": None,
            "recovery_date": None,
            "recovery_days": None,
            "recovered": False,
        }
    peak_value = float(series[0]["value"])
    peak_date = str(series[0]["date"])
    worst_drawdown = 0.0
    worst_peak_date = peak_date
    trough_date = peak_date
    for point in series:
        value = float(point["value"])
        point_date = str(point["date"])
        if value > peak_value:
            peak_value = value
            peak_date = point_date
        drawdown = value / peak_value - 1.0 if peak_value else 0.0
        if drawdown < worst_drawdown:
            worst_drawdown = drawdown
            worst_peak_date = peak_date
            trough_date = point_date
    target_peak = next(
        float(point["value"])
        for point in series
        if str(point["date"]) == worst_peak_date
    )
    recovery_date = next(
        (
            str(point["date"])
            for point in series
            if str(point["date"]) > trough_date
            and float(point["value"]) >= target_peak
        ),
        None,
    )
    recovery_days = (
        (date.fromisoformat(recovery_date) - date.fromisoformat(trough_date)).days
        if recovery_date
        else None
    )
    return {
        "max_drawdown": worst_drawdown,
        "peak_date": worst_peak_date,
        "trough_date": trough_date,
        "recovery_date": recovery_date,
        "recovery_days": recovery_days,
        "recovered": recovery_date is not None,
    }


def _series_statistics(series: list[dict]) -> dict:
    if len(series) < 2:
        return {
            "total_return": None,
            "annualized_return": None,
            "annualized_volatility": None,
            "downside_volatility": None,
            **_drawdown_statistics(series),
        }
    returns = [row["return"] for row in _daily_returns(series)]
    elapsed_days = (
        date.fromisoformat(str(series[-1]["date"]))
        - date.fromisoformat(str(series[0]["date"]))
    ).days
    total_return = float(series[-1]["value"]) / float(series[0]["value"]) - 1.0
    annualized_return = (
        (1.0 + total_return) ** (365.25 / elapsed_days) - 1.0
        if elapsed_days > 0 and total_return > -1.0
        else None
    )
    annualized_volatility = (
        statistics.stdev(returns) * math.sqrt(ANNUAL_TRADING_DAYS)
        if len(returns) >= 2
        else None
    )
    negative_returns = [min(value, 0.0) for value in returns]
    downside_volatility = (
        statistics.stdev(negative_returns) * math.sqrt(ANNUAL_TRADING_DAYS)
        if len(negative_returns) >= 2
        else None
    )
    return {
        "total_return": total_return,
        "annualized_return": annualized_return,
        "annualized_volatility": annualized_volatility,
        "downside_volatility": downside_volatility,
        **_drawdown_statistics(series),
    }


def _aligned_returns(left: list[dict], right: list[dict]) -> tuple[list[float], list[float]]:
    left_map = {row["date"]: row["return"] for row in _daily_returns(left)}
    right_map = {row["date"]: row["return"] for row in _daily_returns(right)}
    dates = sorted(set(left_map) & set(right_map))
    return (
        [float(left_map[day]) for day in dates],
        [float(right_map[day]) for day in dates],
    )


def _relative_statistics(portfolio: list[dict], benchmark: list[dict]) -> dict:
    portfolio_returns, benchmark_returns = _aligned_returns(portfolio, benchmark)
    count = len(portfolio_returns)
    if count < 2:
        return {
            "observations": count,
            "correlation": None,
            "beta": None,
            "tracking_error": None,
        }
    correlation = statistics.correlation(portfolio_returns, benchmark_returns)
    benchmark_variance = statistics.variance(benchmark_returns)
    beta = (
        statistics.covariance(portfolio_returns, benchmark_returns)
        / benchmark_variance
        if benchmark_variance
        else None
    )
    active_returns = [
        portfolio_return - benchmark_return
        for portfolio_return, benchmark_return in zip(
            portfolio_returns, benchmark_returns
        )
    ]
    return {
        "observations": count,
        "correlation": correlation,
        "beta": beta,
        "tracking_error": statistics.stdev(active_returns)
        * math.sqrt(ANNUAL_TRADING_DAYS),
    }


def _normalise_series(
    dates: list[str],
    values: list[float],
    calendar: list[str],
) -> list[dict]:
    if not calendar:
        return []
    base = _asof(
        dates,
        values,
        calendar[0],
        tolerance_days=ASOF_TOLERANCE_DAYS,
    )
    if base in (None, 0):
        return []
    series = []
    for day in calendar:
        value = _asof(
            dates,
            values,
            day,
            tolerance_days=ASOF_TOLERANCE_DAYS,
        )
        if value is not None:
            series.append({"date": day, "value": value / base * 100.0})
    return series


def calculate_current_weight_backcast(
    holdings: list[dict],
    histories: dict[str, list[dict]],
    fx_histories: dict[str, list[dict]],
    *,
    requested_from: str,
    requested_to: str | None = None,
    cash_weight: float = 0.0,
    benchmarks: list[dict] | None = None,
    benchmark_histories: dict[str, list[dict]] | None = None,
) -> dict:
    """Calculate a fixed-current-weight, no-rebalancing EUR backcast."""
    requested_to = requested_to or date.today().isoformat()
    benchmarks = benchmarks or []
    benchmark_histories = benchmark_histories or {}
    total_holding_weight = sum(float(row["weight"]) for row in holdings)
    usable = []
    excluded = []
    for holding in holdings:
        mapping_key = str(holding.get("mapping_key") or holding["ticker"])
        price_currency = str(holding.get("price_currency") or holding["currency"])
        dates, values = _to_eur_index(
            histories.get(mapping_key, histories.get(str(holding["ticker"]), [])),
            price_currency=price_currency,
            fx_points=[] if price_currency == "EUR" else fx_histories.get(price_currency, []),
        )
        first_day = _first_on_or_after(dates, requested_from)
        start_value = _asof(
            dates,
            values,
            requested_from,
            tolerance_days=ASOF_TOLERANCE_DAYS,
        )
        if start_value is None and first_day is not None:
            distance = (
                date.fromisoformat(first_day) - date.fromisoformat(requested_from)
            ).days
            if distance <= ASOF_TOLERANCE_DAYS:
                start_value = _asof(dates, values, first_day)
        end_value = _asof(
            dates,
            values,
            requested_to,
            tolerance_days=ASOF_TOLERANCE_DAYS,
        )
        if start_value is None or end_value is None:
            excluded.append(
                {
                    "symbol": holding["symbol"],
                    "isin": holding.get("isin"),
                    "attempted_ticker": holding.get("ticker"),
                    "currency": price_currency,
                    "weight": float(holding["weight"]),
                    "failure_reason": (
                        "exact share class has no adjusted-price/FX observation "
                        "at the requested three-year start or end"
                    ),
                }
            )
            continue
        usable.append(
            {
                **holding,
                "eur_dates": dates,
                "eur_values": values,
                "start_value": start_value,
            }
        )

    covered_weight = sum(float(row["weight"]) for row in usable)
    excluded_weight = sum(float(row["weight"]) for row in excluded)
    invested_coverage = (
        covered_weight / total_holding_weight if total_holding_weight else 0.0
    )
    modelled_weight = covered_weight + cash_weight
    primary = next(
        (
            benchmark
            for benchmark in benchmarks
            if benchmark["mapping_key"] == PRIMARY_BENCHMARK_KEY
        ),
        None,
    )
    primary_dates: list[str] = []
    if primary is not None:
        primary_dates, _ = _to_eur_index(
            benchmark_histories.get(primary["mapping_key"], []),
            price_currency=str(primary["price_currency"]),
            fx_points=(
                []
                if primary["price_currency"] == "EUR"
                else fx_histories.get(str(primary["price_currency"]), [])
            ),
        )
    calendar = [
        day for day in primary_dates if requested_from <= day <= requested_to
    ]
    if not calendar:
        calendar = sorted(
            {
                day
                for row in usable
                for day in row["eur_dates"]
                if requested_from <= day <= requested_to
            }
        )

    portfolio_series = []
    if usable and modelled_weight > 0:
        for day in calendar:
            modelled_value = cash_weight / modelled_weight
            for holding in usable:
                value = _asof(
                    holding["eur_dates"],
                    holding["eur_values"],
                    day,
                    tolerance_days=ASOF_TOLERANCE_DAYS,
                )
                if value is None:
                    break
                modelled_value += (
                    float(holding["weight"])
                    / modelled_weight
                    * value
                    / float(holding["start_value"])
                )
            else:
                portfolio_series.append(
                    {"date": day, "value": modelled_value * 100.0}
                )

    portfolio_statistics = _series_statistics(portfolio_series)
    benchmark_payload = []
    for benchmark in benchmarks:
        currency = str(benchmark["price_currency"])
        dates, values = _to_eur_index(
            benchmark_histories.get(benchmark["mapping_key"], []),
            price_currency=currency,
            fx_points=[] if currency == "EUR" else fx_histories.get(currency, []),
        )
        series = _normalise_series(dates, values, calendar)
        benchmark_statistics = _series_statistics(series)
        relative = _relative_statistics(portfolio_series, series)
        benchmark_payload.append(
            {
                "mapping_key": benchmark["mapping_key"],
                "name": benchmark["display_name"],
                "role": (
                    "primary"
                    if benchmark["mapping_key"] == PRIMARY_BENCHMARK_KEY
                    else "diagnostic"
                ),
                "ticker": benchmark["ticker"],
                "source": benchmark["source"],
                "source_url": benchmark.get("source_url"),
                "price_currency": currency,
                "series": series,
                **benchmark_statistics,
                **relative,
                "excess_return": (
                    portfolio_statistics["annualized_return"]
                    - benchmark_statistics["annualized_return"]
                    if portfolio_statistics["annualized_return"] is not None
                    and benchmark_statistics["annualized_return"] is not None
                    else None
                ),
                "notes": benchmark.get("notes", ""),
            }
        )

    available = len(portfolio_series) >= 2
    return {
        "available": available,
        "decision_grade": invested_coverage >= 0.90,
        "target_coverage_met": invested_coverage >= 0.95,
        "coverage_grade": (
            "target"
            if invested_coverage >= 0.95
            else "decision-grade"
            if invested_coverage >= 0.90
            else "non-decision-grade"
        ),
        "covered_weight": covered_weight,
        "excluded_weight": excluded_weight,
        "cash_weight": cash_weight,
        "modelled_weight": modelled_weight,
        "invested_coverage_weight": invested_coverage,
        "coverage_weight": invested_coverage,
        "excluded": excluded,
        "series": portfolio_series,
        **portfolio_statistics,
        "benchmarks": benchmark_payload,
        "reason": (
            None
            if available
            else "No holding has complete adjusted-price and EUR FX coverage."
        ),
    }


def _ensure_mapping(
    conn,
    *,
    position: dict,
    instrument: dict,
    effective_from: str,
) -> dict:
    mapping_key = ledger_store.make_instrument_key(
        instrument.get("isin"),
        str(position["symbol"]),
    )
    mapping = ledger_store.get_market_data_mapping(conn, mapping_key=mapping_key)
    if mapping is not None:
        return mapping
    ticker, unverified = map_analyst_ticker(
        str(position["symbol"]),
        instrument.get("listing_exchange"),
    )
    derived = {
        "mapping_key": mapping_key,
        "mapping_type": "holding",
        "display_name": instrument.get("description") or position["symbol"],
        "symbol": position["symbol"],
        "isin": instrument.get("isin"),
        "listing_exchange": instrument.get("listing_exchange"),
        "price_currency": position["currency"],
        "ticker": ticker,
        "source": "ibkr_exchange_rule",
        "source_url": None,
        "is_currency_hedged": False,
        "hedged_currency": None,
        "mapping_version": 1,
        "effective_from": effective_from,
        "verified_at": time.time(),
        "notes": (
            "Deterministic IBKR exchange-suffix mapping; unresolved instruments "
            "remain explicit data-quality exceptions."
            + (" Exchange code is unverified." if unverified else "")
        ),
    }
    ledger_store.upsert_market_data_mappings(conn, [derived])
    return (
        ledger_store.get_market_data_mapping(conn, mapping_key=mapping_key)
        or derived
    )


def build_backcast_payload(
    account_id: str,
    *,
    years: int = BACKCAST_YEARS,
    series_loader: SeriesLoader = download_adjusted_series,
    force_refresh: bool = False,
) -> dict:
    with ledger_store.open_db() as conn:
        seed_identifier_mappings(conn)
        latest = ledger_store.get_broker_equity_summary(conn, account_id=account_id)
        if latest is None:
            return {
                "available": False,
                "series": [],
                "benchmarks": [],
                "excluded": [],
                "reason": "No broker NAV is available.",
            }
        as_of_date = str(latest["report_date"])
        as_of = date.fromisoformat(as_of_date)
        requested_from = as_of.replace(year=as_of.year - years).isoformat()
        fetch_from = (
            date.fromisoformat(requested_from) - timedelta(days=ASOF_TOLERANCE_DAYS)
        ).isoformat()
        positions = ledger_store.get_broker_positions_snapshot(
            conn,
            account_id=account_id,
            as_of_date=as_of_date,
        )
        instruments = {
            int(row["con_id"]): dict(row)
            for row in conn.execute("SELECT * FROM instruments").fetchall()
        }
        holdings = []
        invested_value = 0.0
        for con_id, position in positions.items():
            native = position.get("market_value_native")
            fx = position.get("fx_rate_to_base")
            if native is None or fx is None or float(native) <= 0:
                continue
            instrument = instruments.get(con_id, {})
            mapping = _ensure_mapping(
                conn,
                position=position,
                instrument=instrument,
                effective_from=as_of_date,
            )
            value = float(native) * float(fx)
            invested_value += value
            holdings.append(
                {
                    "mapping_key": mapping["mapping_key"],
                    "symbol": position["symbol"],
                    "isin": instrument.get("isin"),
                    "ticker": mapping["ticker"],
                    "listing_exchange": mapping.get("listing_exchange"),
                    "price_currency": mapping["price_currency"],
                    "currency": mapping["price_currency"],
                    "is_currency_hedged": bool(mapping["is_currency_hedged"]),
                    "hedged_currency": mapping.get("hedged_currency"),
                    "value": value,
                    "mapping_source": mapping["source"],
                    "mapping_notes": mapping["notes"],
                }
            )
        nav = float(latest["total"])
        for holding in holdings:
            holding["weight"] = holding["value"] / nav if nav else 0.0
        cash_weight = max(0.0, 1.0 - invested_value / nav) if nav else 0.0
        benchmarks = ledger_store.list_market_data_mappings(
            conn, mapping_type="benchmark"
        )
        holding_mappings = [
            ledger_store.get_market_data_mapping(
                conn, mapping_key=holding["mapping_key"]
            )
            for holding in holdings
        ]
        currencies = {
            str(mapping["price_currency"])
            for mapping in [*holding_mappings, *benchmarks]
            if mapping is not None and mapping["price_currency"] != "EUR"
        }
        fx_mappings = {}
        for currency in currencies:
            key = f"FX:EUR{currency}"
            mapping = ledger_store.get_market_data_mapping(conn, mapping_key=key)
            if mapping is not None:
                fx_mappings[currency] = mapping

        histories: dict[str, list[dict]] = {}
        provenance = []
        for holding in holdings:
            mapping, observations, snapshot = get_or_refresh_series(
                conn,
                mapping_key=holding["mapping_key"],
                from_date=fetch_from,
                to_date=as_of_date,
                loader=series_loader,
                force_refresh=force_refresh,
            )
            histories[holding["mapping_key"]] = observations
            provenance.append(_provenance(mapping, snapshot))

        fx_histories: dict[str, list[dict]] = {}
        for currency, mapping in fx_mappings.items():
            mapping, observations, snapshot = get_or_refresh_series(
                conn,
                mapping_key=mapping["mapping_key"],
                from_date=fetch_from,
                to_date=as_of_date,
                loader=series_loader,
                force_refresh=force_refresh,
            )
            fx_histories[currency] = observations
            provenance.append(_provenance(mapping, snapshot))

        benchmark_histories: dict[str, list[dict]] = {}
        for benchmark in benchmarks:
            mapping, observations, snapshot = get_or_refresh_series(
                conn,
                mapping_key=benchmark["mapping_key"],
                from_date=fetch_from,
                to_date=as_of_date,
                loader=series_loader,
                force_refresh=force_refresh,
            )
            benchmark_histories[benchmark["mapping_key"]] = observations
            provenance.append(_provenance(mapping, snapshot))

        result = calculate_current_weight_backcast(
            holdings,
            histories,
            fx_histories,
            requested_from=requested_from,
            requested_to=as_of_date,
            cash_weight=cash_weight,
            benchmarks=benchmarks,
            benchmark_histories=benchmark_histories,
        )
    return {
        **result,
        "account_id": account_id,
        "horizon_years": years,
        "holdings_as_of": as_of_date,
        "from_date": (
            result["series"][0]["date"] if result["series"] else requested_from
        ),
        "to_date": (
            result["series"][-1]["date"] if result["series"] else as_of_date
        ),
        "methodology": (
            "Hypothetical buy-and-hold backcast of the reconciled current "
            f"holdings as of {as_of_date}. Initial current weights are fixed; "
            "there is no rebalancing. Adjusted closes include vendor-supported "
            "distributions, splits and corporate actions. Every non-EUR series "
            "is converted daily to EUR. Cash returns 0%; taxes and trading costs "
            "are excluded. Partial results model only the explicitly reported "
            "covered holdings plus cash and are never presented as actual IBKR "
            "performance."
        ),
        "limitations": [
            "Survivorship bias: only holdings present at the current snapshot are included.",
            "Funds or companies launched after the three-year start are excluded rather than synthetically backfilled.",
            "Yahoo Finance adjusted closes are a documented fallback market-data source, not an exchange-certified valuation feed.",
            "Using one market-data provider avoids cross-vendor joins, but does not remove vendor adjustment risk, calendar-alignment noise or ETF-proxy basis risk.",
            "STOXX Europe 600 and S&P 500 Equal Weight use adjusted ETF total-return proxies until licensed official index feeds are configured.",
            "Underlying revenue-currency exposure is not modelled; explicit currency-hedged share classes are identified separately.",
        ],
        "data_sources": provenance,
    }


def _provenance(mapping: dict, snapshot: dict) -> dict:
    source = str(mapping["source"])
    series_types = {
        "yahoo_finance": "Adjusted security history",
        "yahoo_finance_index": "Total-return index history",
        "yahoo_finance_adjusted_etf_proxy": "Adjusted ETF proxy",
        "yahoo_finance_fx": "Daily FX history",
        "ibkr_exchange_rule": "Adjusted security history",
    }
    return {
        "mapping_key": mapping["mapping_key"],
        "ticker": mapping["ticker"],
        "provider": "Yahoo Finance",
        "series_type": series_types.get(source, "Adjusted market history"),
        "identifier_method": source,
        "source": source,
        "source_url": mapping.get("source_url"),
        "snapshot_version": snapshot.get("snapshot_version"),
        "from_date": snapshot.get("from_date"),
        "to_date": snapshot.get("to_date"),
        "row_count": snapshot.get("row_count", 0),
        "adjusted": bool(snapshot.get("adjusted", 0)),
        "status": snapshot.get("status"),
    }
