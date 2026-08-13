"""Optional SEC 13F ingestion behind a small provider boundary."""

from __future__ import annotations

import datetime
from dataclasses import dataclass
from typing import Any, Protocol

from tradingagents.storage import news_store


@dataclass(frozen=True)
class Sec13FHolding:
    cusip: str
    company_name: str
    ticker: str | None = None
    shares: float | None = None
    value_usd: float | None = None
    weight_pct: float | None = None


@dataclass(frozen=True)
class Sec13FSnapshot:
    filing_quarter: str
    holdings: tuple[Sec13FHolding, ...]
    filed_at: str | None = None
    source_url: str | None = None


@dataclass(frozen=True)
class Sec13FFetchResult:
    status: str
    snapshots: tuple[Sec13FSnapshot, ...] = ()
    reason: str | None = None


class Sec13FProvider(Protocol):
    def fetch_recent(self, cik: str, *, limit: int = 2) -> Sec13FFetchResult: ...


def _first_value(row: Any, names: tuple[str, ...]) -> Any:
    for name in names:
        if isinstance(row, dict) and name in row:
            return row[name]
        try:
            value = row[name]
        except (KeyError, TypeError, IndexError):
            continue
        if value is not None:
            return value
    return None


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _quarter_from_period(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    try:
        date = datetime.date.fromisoformat(text[:10])
    except ValueError:
        return None
    return f"{date.year}Q{(date.month - 1) // 3 + 1}"


class EdgarTools13FProvider:
    """Lazy edgartools adapter so the base install has no SEC dependency cost."""

    def fetch_recent(self, cik: str, *, limit: int = 2) -> Sec13FFetchResult:
        try:
            from edgar import Company
        except ImportError:
            return Sec13FFetchResult(
                status="unavailable",
                reason='Install the optional dependency with `pip install "tradingagents[sec13f]"`.',
            )

        try:
            filings = Company(cik).get_filings(form="13F-HR")
            selected = filings.latest(limit)
            filing_rows = list(selected) if not hasattr(selected, "obj") else [selected]
            snapshots: list[Sec13FSnapshot] = []
            for filing in filing_rows:
                report = filing.obj()
                holdings_frame = report.holdings
                records = holdings_frame.to_dict(orient="records")
                period = (
                    getattr(report, "report_period", None)
                    or getattr(filing, "report_date", None)
                    or getattr(filing, "filing_date", None)
                )
                quarter = _quarter_from_period(period)
                if quarter is None:
                    continue
                holdings = tuple(
                    Sec13FHolding(
                        cusip=str(_first_value(row, ("Cusip", "CUSIP", "cusip")) or ""),
                        company_name=str(
                            _first_value(
                                row,
                                ("Issuer", "Name Of Issuer", "nameOfIssuer", "company_name"),
                            )
                            or ""
                        ),
                        ticker=_first_value(row, ("Ticker", "ticker", "Symbol", "symbol")),
                        shares=_optional_float(
                            _first_value(row, ("Shares", "sshPrnamt", "shares"))
                        ),
                        value_usd=_optional_float(
                            _first_value(row, ("Value", "value", "value_usd"))
                        ),
                        weight_pct=_optional_float(
                            _first_value(
                                row,
                                ("Portfolio Value", "Weight", "weight_pct", "Pct"),
                            )
                        ),
                    )
                    for row in records
                    if _first_value(row, ("Cusip", "CUSIP", "cusip"))
                )
                snapshots.append(
                    Sec13FSnapshot(
                        filing_quarter=quarter,
                        holdings=holdings,
                        filed_at=str(getattr(filing, "filing_date", "") or "") or None,
                        source_url=str(getattr(filing, "homepage_url", "") or "") or None,
                    )
                )
            return Sec13FFetchResult(status="ok", snapshots=tuple(snapshots))
        except Exception as exc:  # edgartools exposes several transport/parser exception types
            return Sec13FFetchResult(status="error", reason=str(exc))


def refresh_sec13f(
    conn,
    *,
    provider: Sec13FProvider | None = None,
) -> dict[str, Any]:
    """Refresh configured manager CIKs and persist their two latest filing snapshots."""
    source = provider or EdgarTools13FProvider()
    managers = [
        row
        for row in news_store.list_dataroma_managers(conn, enabled_only=True)
        if row.get("sec_cik")
    ]
    counts: dict[str, Any] = {
        "configured_managers": len(managers),
        "refreshed_managers": 0,
        "holdings": 0,
        "status": "ok",
    }
    errors: dict[str, str] = {}
    for manager in managers:
        result = source.fetch_recent(manager["sec_cik"], limit=2)
        if result.status != "ok":
            errors[manager["manager_code"]] = result.reason or result.status
            if result.status == "unavailable":
                counts["status"] = "unavailable"
            continue
        for snapshot in result.snapshots:
            counts["holdings"] += news_store.replace_sec13f_holdings(
                conn,
                manager_code=manager["manager_code"],
                filing_quarter=snapshot.filing_quarter,
                holdings=[
                    {
                        "cusip": holding.cusip,
                        "ticker": holding.ticker,
                        "company_name": holding.company_name,
                        "shares": holding.shares,
                        "value_usd": holding.value_usd,
                        "weight_pct": holding.weight_pct,
                    }
                    for holding in snapshot.holdings
                ],
                filed_at=snapshot.filed_at,
                source_url=snapshot.source_url,
            )
        counts["refreshed_managers"] += 1
    if errors:
        counts["errors"] = errors
    return counts
