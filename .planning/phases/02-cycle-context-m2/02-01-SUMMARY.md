---
phase: 02-cycle-context-m2
plan: 01
status: complete
requirements: [CYCL-01, CYCL-02, CYCL-03, CYCL-06, CYCL-07, CYCL-08, CYCL-10]
---

# Plan 02-01 — CycleContext dataclass + factory

## What shipped

- `tradingagents/cycle/__init__.py` — re-exports `build_cycle_context`,
  `CycleContext`, `PortfolioContext`, `MemoryView`. (Plan 02-02 extends with
  `PriceCache` re-export.)
- `tradingagents/cycle/context.py` — `@dataclass PortfolioContext`,
  `MemoryView` (read-only adapter over `TradingMemoryLog`),
  `@dataclass CycleContext`, `_default_as_of_date`, `_compute_reconciled`,
  `build_cycle_context` factory.
- `tradingagents/cycle/prices.py` — minimal placeholder `PriceCache` so the
  factory's late import succeeds. **Will be overwritten by Plan 02-02's real
  memoizer on merge** (intentional, see Coordination Notes below).
- `tradingagents/storage/ledger_store.py` — three new typed readers:
  `get_positions_snapshot`, `get_latest_reconciliation`,
  `get_zero_trade_conids`. All keyword-only after `*,`, all use `?` placeholders
  (T-02-01 mitigated). SQ-0 anti-join mirrors `cli/ledger.py:show_drift`.
- `tests/test_cycle_context.py` — 11 `@pytest.mark.unit` tests. All green.

## Verification

- `pytest tests/test_cycle_context.py -m unit -x` → **11 passed**
- `pytest tests/test_ledger_store.py -m unit -x -k
  "get_positions_snapshot or get_latest_reconciliation or
  get_zero_trade_conids"` → 3 passed (added in Task 2).
- Public surface import: `from tradingagents.cycle import build_cycle_context,
  CycleContext, PortfolioContext, MemoryView` → ok.
- `CycleContext.__hash__ is None` (CYCL-10 — mutable, unhashable).
- `grep -c "f\"SELECT\|f'SELECT" tradingagents/storage/ledger_store.py` → 0.

## Locked assumptions

| Lock | Where it surfaces |
|------|-------------------|
| A1 — `load_ohlcv` is the yfinance entrypoint | Plan 02-02 `prices.py` (this plan ships placeholder) |
| A2 — SQ-0 dynamic via `get_zero_trade_conids` | `ledger_store.get_zero_trade_conids`, `_compute_reconciled` |
| A3 — `BDay().rollback()` weekend-only | `_default_as_of_date` |
| A4 — `cash_by_ccy={}` ships empty + WARNING | `build_cycle_context` log + `PortfolioContext` TODO(M3) |
| A6 — `MemoryView.recent(n) == entries[-n:]` | `MemoryView.recent` |

## Known gaps

- **Cash balance (A4 / CYCL-03):** `PortfolioContext.cash_by_ccy` ships empty
  for M2 with WARNING log + `TODO(M3)` comment. M3 NAV computation will
  materialize cash via `ledger_cash_flows` + `ledger_trades.proceeds`.

## Coordination notes for orchestrator merge

This worktree wrote `tradingagents/cycle/prices.py` as a minimal placeholder
so `build_cycle_context`'s late import can resolve. Plan 02-02 (parallel
worktree) wrote the real memoizer at the same path. **Resolution: Plan
02-02's `prices.py` wins** — it provides the full `PriceCache(symbol,
asset_class)` API the M3 orchestrator needs. Verify by running both plans'
test suites post-merge.

`tradingagents/cycle/__init__.py` from this plan re-exports four symbols.
Plan 02-02's `__init__.py` adds `PriceCache` to the same `__all__`. Merge
should union the imports + `__all__` entries (5 names total).

## Self-Check: PASSED
