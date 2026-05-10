# TradingAgents Roadmap

This is the durable record of where TradingAgents is going. The current codebase is a single-asset, single-decision research tool (the paper pipeline). The target is a fully-managed agentic portfolio system that handles stocks **and** ETFs, ingests broker truth from IBKR, and produces a rebalancing plan plus trade list per cycle.

The data plane comes first. Without a real trade ledger, none of the upper layers (cycle context, portfolio context, ETF module, tactic council, synthesizer, risk, execution) have anything real to operate on.

```
[Trade ledger (M1)]      [Market data cache (M2)]      [Agent memory (existing)]
        \                          |                              /
         \                         v                             /
          ----> CycleContext (assembled per cycle, M2) <---------
                       |
            [Stock module] | [ETF module]
                       v
                Tactic council
                       v
              Portfolio synthesizer
                       v
              Risk council | Execution agent
                       v
                     Broker
```

**Why this shape (KISS).** The earlier sketch had a four-source "snapshot service" with hash-addressable immutable bundles. For one user, one account, one cycle a day, that's over-engineered. We need *coherence within a cycle* and a *reconciliation safety gate* — not yet a versioned, replayable artifact store. The leaner design: one assembled-per-cycle dataclass, one new market-data cache, two read-throughs into things that already exist (ledger, agent memory). When a future consumer actually needs to replay a past cycle (M9 reflection or M10 backtest harness), we add hashing + persistence then.

Milestones are executed in order. No jumping ahead. Each milestone has its own detailed plan in `.planning/` when it becomes active.

---

## M1 — Trade Ledger (IBKR Flex Query) ✅ shipped

Delivered on `feature/m1-trade-ledger`. End-to-end against live account `U12126276`:
597 trades + 5,020 instruments + 3,588 FX rates ingested via the YTD Flex pull,
63/64 positions reconcile clean against broker OpenPositions for 2026-05-08.
The single residual delta (Magallanes mutual fund LU1330191542) is a documented
CSV-bootstrap limitation — mutual-fund opening balances are not exposed in the
Activity Statement Trades section.



**Goal.** Pull broker truth from IBKR via Flex Web Service, persist it idempotently into an append-only SQLite ledger, derive positions, reconcile against IBKR-reported positions. Loud-fail on drift.

**Scope-in.**
- Flex Web Service client (token + queryId, XML, stateless).
- Two query types pulled nightly: Trade Confirmation Flex (TCF, intraday-only) for per-execution rows; Activity Flex (Last Business Day) for positions, cash, corp actions, FX rates, financial instrument metadata.
- One-time YTD Activity Flex pull for historical seed.
- Fallback Activity Statement CSV parser for pre-token history (samples in `IBKR-Sample/`).
- Append-only ledger schema (`ledger_trades`, `ledger_corporate_actions`, `ledger_cash_flows`, `flex_pulls`, `positions_snapshot`, `fx_rates_daily`, `reconciliation_log`).
- FIFO lot tracking derived from `OpenCloseIndicator` + `LotID`.
- Position derivation + reconciliation contract.
- CLI: `ledger_pull`, `ledger_backfill_csv`, `ledger_snapshot`, `ledger_reconcile`.

**Scope-out.**
- IBKR TWS/IB Gateway live API. Deferred to M7.
- Any UI work. Backend-only.
- Agent consumption of the ledger. That is M3.

**Dependencies.** None. First milestone.

**Exit criteria.**
- `ledger.db` populated from a successful Flex pull.
- `positions_snapshot` quantities match IBKR-reported positions for at least one as-of date.
- `reconciliation_log` shows zero `BLOCKER` rows on that date.
- Idempotent reruns of all CLI commands produce zero new rows.
- All raw XML preserved on disk with sha256 audit trail in `flex_pulls`.

---

## M2 — Cycle Context (KISS) [planned]

**Why it exists.** Agents in M3+ need a coherent view across the data sources at one moment in time — ledger, prices, prior agent memory. If each agent queries each source whenever it runs, the views drift (one agent sees Tuesday's prices, another sees Wednesday's positions). The fix is *one* assembled object per cycle that every agent reads from. That's it.

**Why this scope, not the originally-sketched "snapshot service".** The earlier framing had a four-source service with hash-addressable immutable bundles, a snapshots table, persisted JSON, and replay-from-disk. For one user, one account, one cycle a day, that is over-engineered. We need:

1. Coherence within a cycle.
2. A safety gate that refuses to dispatch agents on bad data.
3. A price cache so 12+ Layer-1 ETF analysts don't each re-hit yfinance.

That is a small dataclass plus a memoizing fetcher, not a service. When a real consumer needs to replay a past cycle (M9 reflection / M10 backtest harness), we promote it then. **YAGNI is the design principle here, not the excuse.**

**Goal.** A `CycleContext` dataclass, assembled fresh each cycle, that bundles:

```python
@dataclass(frozen=True)
class CycleContext:
    as_of_date: str
    portfolio: PortfolioContext   # holdings, cash, tax lots — from ledger.db
    prices: PriceCache            # memoizing wrapper over tradingagents/dataflows/
    memory: MemoryView            # read-only handle into analysis_store.py
    reconciled: bool              # safety flag — False blocks dispatch
```

- `portfolio` — read from `positions_snapshot` + `ledger_trades`. M1 already provides everything.
- `prices` — new thin layer wrapping `dataflows/{yfinance,alpha_vantage,eodhd,finnhub}` with per-cycle memoization on `(ticker, field)`.
- `memory` — straight read-through into the existing `analysis_store.py`. No new storage.
- `reconciled` — `True` iff `reconciliation_log` has zero unresolved `BLOCKER` rows for `as_of_date`. Orchestrator (M3) refuses to dispatch agents when `False`.

**Scope-in.**
- `tradingagents/cycle/context.py` — the dataclass + `build_cycle_context(as_of_date) -> CycleContext` factory.
- `tradingagents/cycle/prices.py` — `PriceCache` class, memoizes vendor calls per cycle, single fetch path.
- A small CLI to materialise a cycle context for inspection: `python -m tradingagents.cycle.show --as-of YYYY-MM-DD`.
- Reconciliation gate logic (already half-implemented in M1's `reconciliation_log`).

**Scope-out.**
- Persisting cycle contexts to disk or DB. They are ephemeral.
- Content-hashing / replay. Deferred.
- A separate "broker_state" view. The reconciliation gate already covers the only thing we'd use broker state for.
- Agent code that consumes the context. That is M3+.

**Dependencies.** M1.

**Exit criteria.**
- `build_cycle_context(as_of_date)` returns a populated `CycleContext` for a date with no unresolved BLOCKER rows.
- Same date called twice in one process returns equivalent objects (price cache hit on the second call).
- A planted BLOCKER row in `reconciliation_log` flips `reconciled` to `False` without raising; the M3 orchestrator (when it lands) is the one that refuses to proceed.
- Two consecutive sub-process runs produce identical `portfolio` payloads (determinism over the ledger half; prices may differ between runs and that is fine).

**Future direction (not M2).** When a real consumer needs replay — likely M9 reflection or M10 backtest — we add: (a) content hashing of the dataclass, (b) a `cycle_snapshots` table keyed by hash, (c) filesystem-canonical JSON. That promotes `CycleContext` from ephemeral-per-process to versioned-per-cycle. Could even become its own project. For now, KISS.

---

## M3 — Portfolio Context (Orchestrator)

**Goal.** Materialize the orchestrator's portfolio context block — holdings, mandate, risk budget, cash, tax lots — fed from `CycleContext`. Skeleton orchestrator that loads context but does not yet dispatch agents.

**Scope-in.** Portfolio context model; mandate config (target weights, allowed asset classes, risk budget); cash + tax lot derivation from ledger; orchestrator entrypoint that loads + validates context.

**Scope-out.** Stock module / ETF module / tactic council. Orchestrator only dispatches in M4.

**Dependencies.** M1, M2.

**Exit criteria.** Orchestrator builds a `CycleContext` for the live account, derives a complete portfolio context, and validates it against the mandate.

---

## M4 — ETF Module (Layer 1 + 2)

**Goal.** Per-ETF analyst pool emitting structured exposure reports, plus the tactic council that consumes them.

**Scope-in.**
- Layer 1 analysts (parallel per ETF): Holdings (look-through), Flows & Premium, Macro/Regime, Technical, Cost & Structure, Factor.
- Layer 2 tactic council: Strategic, Tactical, Factor Tilt, Trend Follow, Carry/Yield, Risk Parity. Each emits a target portfolio + confidence.
- Stock module integration: existing single-asset pipeline reshaped to emit structured per-stock analysis (Conviction, View, Factors), not decisions.

**Scope-out.** Synthesizer (M5), risk/execution (M6).

**Dependencies.** M3.

**Exit criteria.** Given a portfolio context, the ETF module produces per-ETF exposure reports for every ETF held; the tactic council emits 6 candidate target portfolios with confidence scores.

---

## M5 — Portfolio Synthesizer

**Goal.** Blend tactic council outputs with current holdings + costs into a single target weight vector.

**Scope-in.** Synthesizer that takes (current holdings, tactic-council target portfolios + confidences, transaction costs) and outputs target weights. Conflict resolution between competing tactics.

**Scope-out.** Risk validation (M6).

**Dependencies.** M4.

**Exit criteria.** Given a fixed seed, the synthesizer produces a deterministic target weight vector that respects the mandate's risk budget.

---

## M6 — Risk & Execution (Paper)

**Goal.** Risk council stress-tests the proposed portfolio; execution agent plans trades, costs, taxes. Paper-only — no orders sent.

**Scope-in.** Risk council (Aggressive / Neutral / Safe perspectives); execution agent that produces a rebalancing plan and trade list with cost estimates.

**Scope-out.** Live order placement.

**Dependencies.** M5.

**Exit criteria.** End-to-end run produces a valid trade list whose deltas match the target weight vector within rounding tolerance.

---

## M7 — IBKR Live API

**Goal.** Replace nightly Flex pull as the ledger truth source with live TWS / IB Gateway via `ib_async`. Live fills, position events, real-time reconciliation.

**Scope-in.** `ib_async` client; live execution stream → `ledger_trades`; position event stream → reconciliation; heartbeat / reconnection.

**Scope-out.** Live order placement (still paper through M8).

**Dependencies.** M6, stable ledger contract.

**Exit criteria.** A live trading day's executions land in `ledger_trades` from the API stream, match a parallel Flex pull at end of day.

---

## M8 — Cycle Cadence & Triggering

**Goal.** Decide when the system runs. Daily close? Event-driven (large flow, regime shift, mandate breach)? Manual?

**Scope-in.** Scheduler; trigger conditions (calendar, drift threshold, news event); dry-run vs live mode; and the toggle from paper execution to live order submission.

**Dependencies.** M7.

**Exit criteria.** A cycle runs autonomously on its trigger, with safety gates (manual approval for live submission).

---

## M9 — Memory & Reflection Extension

**Goal.** Cross-cycle learning over portfolio outcomes (not just per-stock), feeding back into agent memory.

**Scope-in.** Reflection over portfolio P/L, attribution by tactic, regime/factor performance. Lessons stored in agent memory and surfaced in the next cycle's context.

**Dependencies.** Several closed cycles in M8.

**Exit criteria.** A measurable lesson from cycle N influences cycle N+1's tactic council weighting.

---

## M10 — Observability & Quality

**Goal.** Eval harness for portfolio decisions. Metrics, dashboards, alerting on drift / tracking error / mandate breaches.

**Scope-in.** Metrics emission; dashboards; alerts; backtest harness against historical ledger.

**Dependencies.** M8.

**Exit criteria.** Live-portfolio dashboard showing P/L, attribution, mandate compliance, reconciliation health.
