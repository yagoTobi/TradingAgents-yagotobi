# TradingAgents Roadmap

This is the durable record of where TradingAgents is going. The current codebase is a single-asset, single-decision research tool (the paper pipeline). The target is a fully-managed agentic portfolio system that handles stocks **and** ETFs, ingests broker truth from IBKR, and produces a rebalancing plan plus trade list per cycle.

The data plane comes first. Without a real trade ledger, none of the upper layers (snapshot service, portfolio context, ETF module, tactic council, synthesizer, risk, execution) have anything real to operate on.

```
[Trade ledger]   [Agent memory]   [Market data]
        \             |               /
         \            v              /
          ----> Snapshot service <----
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

## M2 — Snapshot Service

**Why it exists.** Agents in M3+ make decisions across four data sources — trade ledger, market data, agent memory, broker positions. Without a snapshot service, each agent queries each source at whatever moment it runs, and the views drift. One agent sees Tuesday's prices, another sees Wednesday's positions. The snapshot service freezes a coherent view of all four at one moment, hashes it, and lets every agent in a cycle read from the same `snapshot_id`. Determinism, replay, and a safety gate for the reconciliation contract.

**Goal.** A frozen, hashed, per-cycle bundle over `(portfolio context, market data, agent memory, broker state)` that the agent layer reads from. Content-addressable — same inputs produce same hash, enabling deterministic replay.

**Concretely, a snapshot bundles:**

- `portfolio_context` — holdings, cash, tax lots, mandate, risk budget. Derived from `positions_snapshot` + ledger.
- `market_data` — close prices, intraday quotes, factor exposures, regime indicators for every held instrument and the universe under consideration. Sourced from a new market-data cache that wraps existing `tradingagents/dataflows/{yfinance,alpha_vantage,eodhd,...}`.
- `agent_memory` — recent agent views, lessons learned, prior-cycle outcomes. Sourced from `analysis_store.py` (already exists).
- `broker_state` — broker-reported positions and cash (from latest Activity Flex pull) for one final cross-check.
- `integrity` — flags showing the snapshot was built on reconciled data, prices are fresh, no source missing.

**Scope-in.**
- Snapshot writer — assembles the bundle, computes content hash, persists to a snapshots table + filesystem-canonical JSON.
- Snapshot reader — typed accessor for downstream agents.
- Market-data cache layer — single canonical fetch path; agents never call yfinance/alpha_vantage directly during a cycle.
- **Safety gate** — refusal-to-publish if `reconciliation_log` has unresolved BLOCKER rows for the as-of date.
- CLI entrypoints to publish, list, and inspect snapshots.

**Scope-out.** Agent code that consumes the snapshot. That is M3+. The contract is what M2 ships; the consumers come later.

**Dependencies.** M1 (ledger + reconciliation_log are the upstream).

**Exit criteria.**
- Two consecutive runs of the snapshot service over identical inputs produce identical hashes.
- A planted reconciliation BLOCKER causes the snapshot service to refuse to publish.
- Latest snapshot is reproducibly readable from disk + DB.
- A target test of the form "given snapshot_id X, return portfolio context" works without re-pulling any source.

---

## M3 — Portfolio Context (Orchestrator)

**Goal.** Materialize the orchestrator's portfolio context block — holdings, mandate, risk budget, cash, tax lots — fed from the snapshot. Skeleton orchestrator that loads context but does not yet dispatch agents.

**Scope-in.** Portfolio context model; mandate config (target weights, allowed asset classes, risk budget); cash + tax lot derivation from ledger; orchestrator entrypoint that loads + validates context.

**Scope-out.** Stock module / ETF module / tactic council. Orchestrator only dispatches in M4.

**Dependencies.** M1, M2.

**Exit criteria.** Orchestrator loads a complete portfolio context for the live account from a snapshot and validates it against the mandate.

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
