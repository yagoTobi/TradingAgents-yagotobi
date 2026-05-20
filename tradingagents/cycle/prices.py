"""Per-process price memoizer over the existing yfinance dataflow.

Wraps tradingagents.dataflows.stockstats_utils.load_ohlcv (NOT
y_finance.get_YFin_data_online — see RESEARCH Pitfall 2; the latter
returns CSV-formatted strings shaped for LLM consumption).

A1 LOCKED: load_ohlcv is the underlying call. D-06 'no new vendor wiring'
is satisfied — load_ohlcv reuses the same yfinance + on-disk cache path.

Invariants:
  - At most one fetch per (symbol.upper(), as_of_date) per instance (CYCL-04, D-08)
  - Failed fetches log WARNING + return None (CYCL-05, ERRH-03, D-09)
  - Asset class filter: only STK + ETF fetched (D-04, D-07)
  - No DB connections held; pure in-memory state
"""
from __future__ import annotations

import logging
from typing import Optional

from tradingagents.dataflows.stockstats_utils import load_ohlcv

logger = logging.getLogger(__name__)


class PriceCache:
    """Per-process memoizing price fetcher. One yfinance hit per (symbol, as_of)."""

    _ALLOWED: frozenset[str] = frozenset({"STK", "ETF"})  # D-07

    def __init__(self, as_of_date: str) -> None:
        self.as_of_date = as_of_date
        self._cache: dict[tuple[str, str], Optional[float]] = {}
        self._missing: list[str] = []

    def get(self, symbol: str, asset_class: str) -> Optional[float]:
        """Return last close on/before as_of_date, or None.

        None paths (per D-04/D-07/D-09):
          - asset_class not in {STK, ETF}
          - load_ohlcv returns empty DataFrame
          - load_ohlcv raises any exception
        """
        if asset_class not in self._ALLOWED:
            return None  # D-04, D-07 — no fetch, no cache entry, no missing tracking
        key = (symbol.upper(), self.as_of_date)
        if key in self._cache:
            return self._cache[key]
        try:
            df = load_ohlcv(symbol, self.as_of_date)
            if df is None or df.empty or "Close" not in df.columns:
                raise ValueError("empty OHLCV frame")
            price = float(df["Close"].iloc[-1])
            self._cache[key] = price
            return price
        except Exception as e:  # noqa: BLE001 — ERRH-03: log + None, never raise
            logger.warning(
                "price fetch failed: symbol=%s source=yfinance error=%s",
                symbol, e,
            )
            self._cache[key] = None
            if symbol not in self._missing:
                self._missing.append(symbol)
            return None

    def coverage_pct(self, symbols: list[str]) -> float:
        """Percentage of given symbols that resolved to a non-None price.

        Used by cycle/show --json (D-13). Only counts symbols that have been
        attempted (in self._cache); symbols never fetched are treated as missing.
        """
        if not symbols:
            return 0.0
        priced = sum(
            1 for s in symbols
            if self._cache.get((s.upper(), self.as_of_date)) is not None
        )
        return 100.0 * priced / len(symbols)

    def missing_symbols(self) -> list[str]:
        """List of symbols whose fetch returned None. Deduped, insertion-ordered."""
        return list(self._missing)
