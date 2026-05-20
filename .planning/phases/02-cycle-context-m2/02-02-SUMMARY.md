---
phase: 02-cycle-context-m2
plan: 02
subsystem: cycle/prices
tags: [cycle, prices, cache, yfinance, memoizer]
requirements:
  - CYCL-04
  - CYCL-05
  - ERRH-03
dependency-graph:
  requires:
    - "tradingagents/dataflows/stockstats_utils.py:load_ohlcv (existing — A1 lock)"
  provides:
    - "tradingagents.cycle.PriceCache — per-(symbol, as_of_date) memoizer"
    - "PriceCache.coverage_pct(symbols) — coverage stat for cycle/show (D-13)"
    - "PriceCache.missing_symbols() — failed-fetch list for cycle/show (D-09)"
  affects:
    - "tradingagents/cycle/__init__.py (re-exports PriceCache; coordinates with plan 02-01 in parallel worktree)"
tech-stack:
  added: []
  patterns:
    - "Module-top import + monkeypatch.setattr — same pattern as test_ledger_store.py:160"
    - "frozenset class-level allowlist — _ALLOWED = frozenset({'STK', 'ETF'})"
    - "ERRH-03 warning-not-raise — try/except Exception → logger.warning + return None"
    - "Cache-by-tuple-key — dict[tuple[str, str], Optional[float]] keyed on (symbol.upper(), as_of_date)"
key-files:
  created:
    - "tradingagents/cycle/prices.py — 84 lines, PriceCache class with get/coverage_pct/missing_symbols"
    - "tradingagents/cycle/__init__.py — 12 lines, package init re-exporting PriceCache"
    - "tests/test_cycle_prices.py — 134 lines, 7 unit tests"
  modified: []
decisions:
  - "A1 LOCKED: load_ohlcv (NOT y_finance.get_YFin_data_online) is the underlying yfinance entry point; the latter returns CSV strings shaped for LLM consumption (see prices.py docstring + RESEARCH Pitfall 2)"
  - "load_ohlcv imported at module top (not lazy-imported inside get) so tests monkeypatch via prices_mod.load_ohlcv — same idiom as test_ledger_store.py rolling-back-on-failure test"
  - "Cache key is (symbol.upper(), self.as_of_date) — case-insensitive symbol, date-scoped to prevent leak across same-process re-builds (D-08)"
  - "_ALLOWED is a frozenset class attribute (not module global) — instance-scoped semantics, no shared mutation hazard"
  - "ValueError raised internally on empty/malformed DataFrame so the same except-Exception handler logs the WARNING — single error path (CYCL-05 + ERRH-03 unified)"
  - "missing_symbols deduped via 'if symbol not in self._missing' — insertion-order preserved (test_missing_symbols_tracking enforces this)"
metrics:
  duration_seconds: 160
  duration_human: "~2m"
  completed_date: "2026-05-20"
  tasks_completed: 2
  files_created: 3
  files_modified: 0
  tests_added: 7
  tests_green: 7
---

# Phase 02 Plan 02: PriceCache Memoizer Summary

PriceCache memoizes yfinance lookups per `(symbol.upper(), as_of_date)`, gates fetches to STK/ETF asset classes, logs WARNING + returns None on any failure (never raises), and exposes `coverage_pct` / `missing_symbols` helpers for plan 02-03's `cycle/show` CLI consumption — all over the existing `tradingagents.dataflows.stockstats_utils.load_ohlcv` entry point (A1 lock confirmed).

## What Shipped

### `tradingagents/cycle/prices.py` (new, 84 lines)

Public surface:

```python
class PriceCache:
    _ALLOWED: frozenset[str] = frozenset({"STK", "ETF"})  # D-07

    def __init__(self, as_of_date: str) -> None: ...
    def get(self, symbol: str, asset_class: str) -> Optional[float]: ...
    def coverage_pct(self, symbols: list[str]) -> float: ...
    def missing_symbols(self) -> list[str]: ...
```

Three internal-state fields:
- `self.as_of_date: str` — date-scope for cache keys
- `self._cache: dict[tuple[str, str], Optional[float]]` — memoization table
- `self._missing: list[str]` — insertion-ordered, deduped failed-symbol log

`load_ohlcv` is imported at module top (line 21) — this is load-bearing for test mockability. The Wave 1 tests rely on `monkeypatch.setattr(prices_mod, "load_ohlcv", fake_load)`, which only works when the symbol is bound at the module level. Lazy-importing inside `.get()` would silently break every test in the file.

### `tradingagents/cycle/__init__.py` (new, 12 lines)

Re-exports `PriceCache` for the `from tradingagents.cycle import PriceCache` consumer surface. Plan 02-01 (in parallel worktree `agent-ae4d2bebb0d46ba48`) adds `CycleContext`, `PortfolioContext`, `MemoryView`, and `build_cycle_context` to the same package — the orchestrator merges both contributions when waves land.

### `tests/test_cycle_prices.py` (new, 134 lines, 7 tests)

| Test | Requirement | What it pins |
|------|-------------|--------------|
| `test_memoization_one_fetch_per_key` | CYCL-04 | Two `cache.get("AAPL", "STK")` calls + one `cache.get("aapl", "STK")` (case-insensitive) trigger exactly one `load_ohlcv` call |
| `test_warning_on_missing` | CYCL-05 | Empty DataFrame → returns None + WARNING with symbol |
| `test_failure_logs_warning` | ERRH-03 | `load_ohlcv` raises RuntimeError → returns None + WARNING contains symbol AND `"yfinance"` |
| `test_cache_key_includes_date` | D-08 | Same symbol on different `as_of_date` → two distinct fetches |
| `test_asset_class_filter` | D-04, D-07 | FUND, OPT, FX → return None without calling `load_ohlcv` (zero recorded calls) |
| `test_coverage_pct` | D-13 | 2-of-3 priced → ~66.66; empty input → 0.0 (no divide-by-zero) |
| `test_missing_symbols_tracking` | D-09 | `cache.get("AAPL")` twice + `cache.get("MSFT")` → `["AAPL", "MSFT"]` (deduped, insertion-ordered) |

## Verification

| Gate | Command | Result |
|------|---------|--------|
| RED (Task 1) | `pytest tests/test_cycle_prices.py -m unit` after Task 1 | 7 failed (expected — `pytest.fail` stubs) |
| GREEN (Task 2) | `pytest tests/test_cycle_prices.py -m unit -x` | 7 passed |
| Plan-level smoke | `python3 -c "from tradingagents.cycle.prices import PriceCache; c = PriceCache(as_of_date='2026-05-15'); print('PriceCache: ok')"` | `PriceCache: ok` |
| Re-export | `python3 -c "from tradingagents.cycle import PriceCache; print('reexport ok')"` | `reexport ok` |
| Full unit suite | `pytest -m unit` | 135 passed, 0 failed (no regressions) |
| A1 lock (no y_finance import) | `grep -c "from tradingagents.dataflows.y_finance import\|import tradingagents.dataflows.y_finance" tradingagents/cycle/prices.py` | 0 |

## TDD Gate Compliance

- RED gate: commit `44732cb` (`test(02-02): add failing PriceCache test stubs`) — 7 stubs, all `pytest.fail`
- GREEN gate: commit `ec50bb9` (`feat(02-02): implement PriceCache memoizer`) — 7 stubs filled, all green
- REFACTOR gate: not needed — implementation matches the RESEARCH skeleton verbatim, no cleanup pass required.

## Key Decisions Made

1. **A1 lock confirmed in code:** `prices.py` imports only `load_ohlcv` from `stockstats_utils`; `y_finance.get_YFin_data_online` is mentioned in the docstring as an explicit anti-pattern reference. The `grep -c y_finance` check returns 1 (docstring reference), and the import-blocking acceptance criterion (`grep -c "from tradingagents.dataflows.y_finance import\|import tradingagents.dataflows.y_finance"`) returns 0.

2. **Single error path for missing + failure:** Empty DataFrame raises `ValueError("empty OHLCV frame")` internally, which is then caught by the same `except Exception` handler that catches yfinance exceptions. Both CYCL-05 (missing data) and ERRH-03 (transient failure) thus share one warning-and-cache-None code path. `test_warning_on_missing` and `test_failure_logs_warning` exercise both branches independently.

3. **`coverage_pct` counts only attempted-and-succeeded:** The implementation iterates the input symbol list and checks `self._cache.get(...) is not None`. Symbols never `.get()`-ed are treated as missing — this matches D-13's "fraction of position symbols with live prices" semantics that plan 02-03 will surface in `cycle/show --json`. Empty input list returns `0.0` (not divide-by-zero).

4. **`missing_symbols` is instance-scoped + deduped:** The check `if symbol not in self._missing` keeps insertion order while preventing duplicates from idempotent `.get()` calls. `test_missing_symbols_tracking` asserts `["AAPL", "MSFT"]` after AAPL is fetched twice.

5. **`__init__.py` is per-worktree:** This worktree only re-exports `PriceCache`. Plan 02-01 in the parallel worktree (`agent-ae4d2bebb0d46ba48`) adds `CycleContext`, `PortfolioContext`, `MemoryView`, `build_cycle_context`. The orchestrator's wave-merge logic combines both contributions; this avoids a fake "import build_cycle_context" line in this worktree that would break the smoke import.

## Deviations from Plan

None — plan executed exactly as written.

The plan-level acceptance criterion `pytest tests/test_cycle_context.py -m unit -x` (line 487 of the plan, "no regression on plan 02-01 tests") could not be verified in this worktree because `tests/test_cycle_context.py` is created by plan 02-01 in a parallel worktree. The orchestrator's post-merge verification gate will run that check after both wave-1 plans land. The full unit suite available in this worktree (135 tests) is green.

## Authentication Gates

None — no auth required for this plan.

## Threat Flags

None — no new trust boundaries introduced. The single new surface (`PriceCache.get`) is already covered by the plan's `<threat_model>` (T-02-03 + T-02-03b, both `mitigate` disposition; mitigations enforced via `_ALLOWED` allowlist + try/except wrapper, both shipped).

## Commits

| Task | Hash | Message |
|------|------|---------|
| 1 (RED) | `44732cb` | `test(02-02): add failing PriceCache test stubs (Wave 0)` |
| 2 (GREEN) | `ec50bb9` | `feat(02-02): implement PriceCache memoizer over load_ohlcv (Wave 1)` |

## Self-Check: PASSED

Created files exist:
- `tradingagents/cycle/prices.py` — FOUND
- `tradingagents/cycle/__init__.py` — FOUND
- `tests/test_cycle_prices.py` — FOUND

Commits exist:
- `44732cb` — FOUND on `worktree-agent-a0628476c14b969e6`
- `ec50bb9` — FOUND on `worktree-agent-a0628476c14b969e6`
