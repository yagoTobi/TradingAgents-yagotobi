"""Deterministic portfolio-level performance, mandate and risk analytics."""

from __future__ import annotations

import math
import os
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta

from tradingagents.dataflows.ibkr.models import CashFlowType
from tradingagents.storage import ledger_store

ACCOUNT_HISTORY_START = "2025-01-01"
ACTIVE_PROGRAM_START = "2025-09-30"
MANDATE_START = "2026-08-29"

_EXTERNAL_TYPES = {
    CashFlowType.DEPOSIT.value,
    CashFlowType.WITHDRAWAL.value,
}


def _iso_day(value: str) -> str:
    return value[:10]


def _base_amount(flow: dict, issues: list[dict]) -> float | None:
    amount = float(flow["amount"])
    currency = str(flow["currency"])
    fx = flow.get("fx_rate_to_base")
    if fx is not None:
        return amount * float(fx)
    if currency == "EUR":
        return amount
    issues.append(
        {
            "code": "missing-flow-fx",
            "severity": "error",
            "message": f"Missing EUR conversion for {currency} cash flow on {_iso_day(flow['flow_dt'])}.",
        }
    )
    return None


def _daily_returns(nav_rows: list[dict], external_by_day: dict[str, float]) -> list[dict]:
    returns: list[dict] = []
    for previous, current in zip(nav_rows, nav_rows[1:]):
        start = float(previous["total"])
        end = float(current["total"])
        flow = external_by_day.get(current["report_date"], 0.0)
        # IBKR daily performance treats deposits/withdrawals as available at
        # the start of the valuation day. This convention reconciles to the
        # official ChangeInNAV TWR to within source rounding.
        denominator = start + flow
        value = (end / denominator - 1.0) if denominator else 0.0
        returns.append(
            {
                "date": current["report_date"],
                "return": value,
                "nav": end,
                "external_flow": flow,
            }
        )
    return returns


def _xirr(cash_flows: list[tuple[date, float]]) -> float | None:
    if not cash_flows or not any(v < 0 for _, v in cash_flows) or not any(
        v > 0 for _, v in cash_flows
    ):
        return None
    origin = cash_flows[0][0]

    def npv(rate: float) -> float:
        return sum(
            value / ((1.0 + rate) ** ((day - origin).days / 365.0))
            for day, value in cash_flows
        )

    low, high = -0.9999, 10.0
    low_value, high_value = npv(low), npv(high)
    if low_value * high_value > 0:
        return None
    for _ in range(160):
        mid = (low + high) / 2
        value = npv(mid)
        if abs(value) < 1e-7:
            return mid
        if low_value * value <= 0:
            high = mid
            high_value = value
        else:
            low = mid
            low_value = value
    return (low + high) / 2


def calculate_performance(nav_rows: list[dict], flows: list[dict]) -> dict:
    """Calculate flow-adjusted account returns from broker NAV observations."""
    if not nav_rows:
        return {
            "available": False,
            "series": [],
            "daily_returns": [],
        }
    issues: list[dict] = []
    external_by_day: dict[str, float] = defaultdict(float)
    external_events: list[tuple[date, float]] = []
    first_day = nav_rows[0]["report_date"]
    last_day = nav_rows[-1]["report_date"]
    for flow in flows:
        flow_day = _iso_day(flow["flow_dt"])
        if flow["flow_type"] not in _EXTERNAL_TYPES or not (
            first_day < flow_day <= last_day
        ):
            continue
        converted = _base_amount(flow, issues)
        if converted is None:
            continue
        external_by_day[flow_day] += converted
        external_events.append((date.fromisoformat(flow_day), converted))

    daily = _daily_returns(nav_rows, external_by_day)
    twr = math.prod(1.0 + row["return"] for row in daily) - 1.0
    opening = float(nav_rows[0]["total"])
    ending = float(nav_rows[-1]["total"])
    contributions = sum(external_by_day.values())
    result = ending - opening - contributions
    xirr_flows = [(date.fromisoformat(first_day), -opening)]
    xirr_flows.extend((day, -value) for day, value in external_events)
    xirr_flows.append((date.fromisoformat(last_day), ending))

    peak = opening
    max_drawdown = 0.0
    drawdown_series = []
    for row in nav_rows:
        nav = float(row["total"])
        peak = max(peak, nav)
        drawdown = nav / peak - 1.0 if peak else 0.0
        max_drawdown = min(max_drawdown, drawdown)
        drawdown_series.append({"date": row["report_date"], "drawdown": drawdown})
    return_values = [row["return"] for row in daily]
    volatility = (
        statistics.stdev(return_values) * math.sqrt(252)
        if len(return_values) >= 2
        else None
    )
    downside = [min(value, 0.0) for value in return_values]
    downside_volatility = (
        statistics.stdev(downside) * math.sqrt(252) if len(downside) >= 2 else None
    )
    return {
        "available": True,
        "from_date": first_day,
        "to_date": last_day,
        "opening_nav": opening,
        "ending_nav": ending,
        "net_external_contributions": contributions,
        "net_investment_result": result,
        "twr": twr,
        "xirr": _xirr(xirr_flows),
        "annualized_volatility": volatility,
        "downside_volatility": downside_volatility,
        "max_drawdown": max_drawdown,
        "series": [
            {"date": row["report_date"], "nav": float(row["total"])}
            for row in nav_rows
        ],
        "daily_returns": daily,
        "drawdowns": drawdown_series,
        "issues": issues,
    }


def select_performance_flows(
    flows: list[dict],
    official_changes: list[dict],
) -> list[dict]:
    """Prefer broker Flex flows over bootstrap CSV when official periods exist."""
    if not official_changes:
        return flows
    flex_flows = [flow for flow in flows if flow.get("source") == "flex_activity"]
    return flex_flows or flows


def _attribution(changes: list[dict]) -> list[dict]:
    fields = [
        ("Market movement", "mtm"),
        ("Realized", "realized"),
        ("Unrealized change", "change_in_unrealized"),
        ("Dividends", "dividends"),
        ("Interest", "interest"),
        ("Withholding tax", "withholding_tax"),
        ("Commissions", "commissions"),
        ("Transaction tax", "transaction_tax"),
        ("Other fees", "other_fees"),
        ("Dividend accrual", "change_in_dividend_accruals"),
        ("Interest accrual", "change_in_interest_accruals"),
        ("FX translation", "fx_translation"),
        ("Other", "other"),
    ]
    return [
        {
            "label": label,
            "value": sum(float(change.get(field) or 0.0) for change in changes),
        }
        for label, field in fields
    ]


def _select_non_overlapping_periods(changes: list[dict]) -> list[dict]:
    """Prefer the longest official periods and reject rolling-window overlap."""
    candidates = sorted(
        changes,
        key=lambda row: (
            date.fromisoformat(row["period_to"])
            - date.fromisoformat(row["period_from"])
        ).days,
        reverse=True,
    )
    selected: list[dict] = []
    for row in candidates:
        start = date.fromisoformat(row["period_from"])
        end = date.fromisoformat(row["period_to"])
        if any(
            not (
                end < date.fromisoformat(existing["period_from"])
                or start > date.fromisoformat(existing["period_to"])
            )
            for existing in selected
        ):
            continue
        selected.append(row)
    return sorted(selected, key=lambda row: row["period_from"])


def _official_twr(
    changes: list[dict],
    *,
    nav_from: str,
    nav_to: str,
) -> float | None:
    if not changes:
        return None
    first_required = date.fromisoformat(nav_from) + timedelta(days=1)
    last_required = date.fromisoformat(nav_to)
    first = date.fromisoformat(changes[0]["period_from"])
    last = date.fromisoformat(changes[-1]["period_to"])
    if first > first_required or last < last_required:
        return None
    for previous, current in zip(changes, changes[1:]):
        previous_end = date.fromisoformat(previous["period_to"])
        current_start = date.fromisoformat(current["period_from"])
        if current_start > previous_end + timedelta(days=1):
            return None
    twrs = [
        float(row["twr_percent"]) / 100.0
        for row in changes
        if row.get("twr_percent") is not None
    ]
    return math.prod(1.0 + value for value in twrs) - 1.0 if twrs else None
    return [
        {
            "label": label,
            "value": sum(float(row.get(key) or 0.0) for row in changes),
        }
        for label, key in fields
    ]


def _concentration(positions: dict[int, dict]) -> dict:
    values = []
    currency_values: dict[str, float] = defaultdict(float)
    for row in positions.values():
        native = row.get("market_value_native")
        fx = row.get("fx_rate_to_base")
        if native is None or fx is None:
            continue
        value = float(native) * float(fx)
        values.append((row["symbol"], value))
        currency_values[str(row["currency"])] += value
    total = sum(value for _, value in values)
    weighted = [
        {"symbol": symbol, "value": value, "weight": value / total if total else 0.0}
        for symbol, value in sorted(values, key=lambda item: item[1], reverse=True)
    ]
    return {
        "top_positions": weighted[:10],
        "position_count": len(weighted),
        "largest_position_weight": weighted[0]["weight"] if weighted else 0.0,
        "top_5_weight": sum(row["weight"] for row in weighted[:5]),
        "top_10_weight": sum(row["weight"] for row in weighted[:10]),
        "hhi": sum(row["weight"] ** 2 for row in weighted),
        "effective_position_count": (
            1.0 / sum(row["weight"] ** 2 for row in weighted)
            if weighted
            else 0.0
        ),
        "currency_proxy": [
            {"currency": currency, "value": value, "weight": value / total if total else 0.0}
            for currency, value in sorted(
                currency_values.items(), key=lambda item: item[1], reverse=True
            )
        ],
        "currency_methodology": "Instrument currency proxy; underlying revenue exposure is not available from IBKR Flex.",
    }


def _mandate_compliance(
    mandate: dict | None,
    positions: dict[int, dict],
    instruments: dict[int, dict],
    mappings: dict[str, dict],
    latest_nav: dict | None,
) -> dict:
    if mandate is None or latest_nav is None:
        return {"available": False, "rules": [], "mapping_coverage": 0.0}
    nav = float(latest_nav["total"])
    by_subcategory: dict[int, float] = defaultdict(float)
    position_weights: list[tuple[str, float]] = []
    mapped_value = 0.0
    invested_value = 0.0
    for con_id, position in positions.items():
        native = position.get("market_value_native")
        fx = position.get("fx_rate_to_base")
        if native is None or fx is None:
            continue
        value = float(native) * float(fx)
        invested_value += value
        position_weights.append(
            (str(position["symbol"]), value / nav * 100.0 if nav else 0.0)
        )
        instrument = instruments.get(con_id, {})
        key = ledger_store.make_instrument_key(
            instrument.get("isin"),
            str(position["symbol"]),
        )
        mapping = mappings.get(key)
        if mapping is not None:
            by_subcategory[int(mapping["subcategory_id"])] += value
            mapped_value += value

    rules = []
    largest = max(position_weights, key=lambda item: item[1], default=(None, None))
    for rule in mandate["rules"]:
        actual: float | None
        detail: str | None = None
        if rule["rule_key"] == "cash":
            actual = float(latest_nav["cash"]) / nav * 100.0 if nav else 0.0
        elif rule["rule_key"] == "single-position":
            actual = largest[1]
            detail = largest[0]
        elif rule["rule_type"] == "allocation":
            ids = rule.get("mapped_subcategory_ids", [])
            actual = (
                sum(by_subcategory.get(int(subcategory_id), 0.0) for subcategory_id in ids)
                / nav
                * 100.0
                if nav and ids
                else None
            )
        else:
            # Speculative classification is not inferable deterministically
            # from IBKR fields or the current subcategory taxonomy.
            actual = None
        minimum = rule.get("minimum_percent")
        maximum = rule.get("maximum_percent")
        if actual is None:
            status = "unknown"
        elif minimum is not None and actual < float(minimum):
            status = "below"
        elif maximum is not None and actual > float(maximum):
            status = "above"
        else:
            status = "within"
        rules.append(
            {
                "rule_key": rule["rule_key"],
                "label": rule["label"],
                "actual_percent": actual,
                "minimum_percent": minimum,
                "target_percent": rule.get("target_percent"),
                "maximum_percent": maximum,
                "review_above_percent": rule.get("review_above_percent"),
                "approval_above_percent": rule.get("approval_above_percent"),
                "status": status,
                "detail": detail,
            }
        )
    return {
        "available": True,
        "as_of_date": latest_nav["report_date"],
        "mapping_coverage": mapped_value / invested_value if invested_value else 0.0,
        "rules": rules,
    }


def build_analytics_payload(
    account_id: str | None = None,
    *,
    from_date: str | None = None,
    to_date: str | None = None,
) -> dict:
    """Build the route-backed analytics payload from persisted broker facts."""
    account_id = account_id or os.environ.get("IBKR_ACCOUNT_ID") or "U12126276"
    from_date = from_date or ACCOUNT_HISTORY_START
    to_date = to_date or date.today().isoformat()
    with ledger_store.open_db() as conn:
        nav = ledger_store.list_broker_equity_summaries(
            conn,
            account_id=account_id,
            from_date=from_date,
            to_date=to_date,
        )
        if from_date:
            anchor = conn.execute(
                """
                SELECT *
                FROM broker_equity_summary
                WHERE account_id = ? AND report_date < ?
                ORDER BY report_date DESC
                LIMIT 1
                """,
                (account_id, from_date),
            ).fetchone()
            if anchor is not None and (
                not nav or anchor["report_date"] != nav[0]["report_date"]
            ):
                nav.insert(0, dict(anchor))
        flows = ledger_store.get_cash_flows(conn, account_id=account_id, as_of_date=to_date)
        changes = ledger_store.list_broker_nav_changes(
            conn,
            account_id=account_id,
            from_date=from_date,
            to_date=to_date,
        )
        mandate = ledger_store.get_mandate(conn)
        positions = ledger_store.get_broker_positions_snapshot(
            conn,
            account_id=account_id,
            as_of_date=to_date,
        )
        instruments = {
            int(row["con_id"]): dict(row)
            for row in conn.execute("SELECT * FROM instruments").fetchall()
        }
        mappings = ledger_store.get_instrument_subcategories(conn)
        pulls = [
            dict(row)
            for row in conn.execute(
                """
                SELECT run_id, query_id, pulled_at, period_from, period_to,
                       nav_change_count, status
                FROM flex_pulls
                ORDER BY pulled_at DESC
                LIMIT 20
                """
            ).fetchall()
        ]
    selected_changes = _select_non_overlapping_periods(changes)
    performance_flows = select_performance_flows(flows, selected_changes)
    performance = calculate_performance(nav, performance_flows)
    official_twr = (
        _official_twr(
            selected_changes,
            nav_from=performance["from_date"],
            nav_to=performance["to_date"],
        )
        if performance.get("available")
        else None
    )
    if official_twr is not None and performance.get("available"):
        performance["calculated_twr"] = performance["twr"]
        performance["official_twr"] = official_twr
        performance["twr_difference"] = performance["twr"] - official_twr
        performance["twr"] = official_twr
    if selected_changes and performance.get("available"):
        official_contributions = sum(
            float(row.get("deposits_withdrawals") or 0.0)
            for row in selected_changes
        )
        performance["calculated_external_contributions"] = performance[
            "net_external_contributions"
        ]
        performance["external_contribution_difference"] = (
            performance["net_external_contributions"] - official_contributions
        )
        performance["net_external_contributions"] = official_contributions
        performance["net_investment_result"] = (
            performance["ending_nav"]
            - performance["opening_nav"]
            - official_contributions
        )
    latest_day = nav[-1]["report_date"] if nav else None
    quality_issues = list(performance.get("issues", []))
    if not nav:
        quality_issues.append(
            {"code": "no-nav-history", "severity": "error", "message": "No broker NAV history is stored."}
        )
    elif latest_day and (date.today() - date.fromisoformat(latest_day)).days > 3:
        quality_issues.append(
            {"code": "stale-nav", "severity": "warning", "message": f"Latest NAV is {latest_day}."}
        )
    quality_issues.append(
        {
            "code": "currency-proxy",
            "severity": "info",
            "message": "Currency risk currently uses instrument currency, not underlying revenue exposure.",
        }
    )
    return {
        "account_id": account_id,
        "base_currency": "EUR",
        "generated_at": datetime.now().astimezone().isoformat(),
        "clocks": {
            "account_history_start": ACCOUNT_HISTORY_START,
            "active_program_start": ACTIVE_PROGRAM_START,
            "mandate_effective_from": MANDATE_START,
        },
        "performance": performance,
        "attribution": _attribution(selected_changes),
        "official_periods": selected_changes,
        "risk": {**_concentration(positions), "return_statistics": {
            key: performance.get(key)
            for key in ("annualized_volatility", "downside_volatility", "max_drawdown")
        }},
        "mandate": mandate,
        "mandate_compliance": _mandate_compliance(
            mandate,
            positions,
            instruments,
            mappings,
            nav[-1] if nav else None,
        ),
        "backcast": {
            "available": False,
            "horizon_years": 3,
            "methodology": "Hypothetical current-weight backcast is disabled until adjusted-price and FX coverage is complete.",
            "reason": "Adjusted total-return histories and benchmark weights require configuration.",
        },
        "data_quality": {
            "latest_nav_date": latest_day,
            "nav_observations": len(nav),
            "cash_flow_rows": len(performance_flows),
            "official_period_rows": len(selected_changes),
            "issues": quality_issues,
            "recent_pulls": pulls,
        },
    }
