"""PriceCache placeholder — full implementation lands in Plan 02-02.

Plan 02-01 (build_cycle_context) does a late import of `PriceCache` so the
factory can ship before the price layer. This module provides the minimal
surface needed for that late import:

    from tradingagents.cycle.prices import PriceCache

Plan 02-02 will replace this stub with the full memoizing wrapper around
`tradingagents.dataflows.y_finance.load_ohlcv`. Until then, the dataclass
exists purely so `build_cycle_context` can construct a CycleContext without
ImportError.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional


@dataclass
class PriceCache:
    """Minimal placeholder. Plan 02-02 ships the full memoizing implementation.

    Attributes:
        as_of_date: cycle as-of date used as part of the cache key (D-08).
        _cache: per-(symbol, as_of_date) memo. Stays empty until Plan 02-02
            wires the yfinance fetch path.
    """

    as_of_date: str
    _cache: dict[str, Optional[float]] = field(default_factory=dict)

    def get(self, symbol: str) -> Optional[float]:
        """Plan 02-02 expands this to fetch via load_ohlcv. M2 placeholder returns None."""
        return self._cache.get(symbol)
