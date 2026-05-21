# Roadmap: TradingAgents — Personal Portfolio System

## Overview

Data plane first, agents second. IBKR broker truth flows through a reconciliation-gated `CycleContext` into a multi-analyst LangGraph orchestration that produces a paper rebalancing plan. Six phases (M1–M6) build the v1 data+agent MVP. M1 is shipped and live-verified (597 trades, 63/64 positions clean). M2 is active.

## Phases

- [x] **Phase 1: Trade Ledger (M1)** - IBKR Flex ingestion, append-only ledger, FIFO lot tracking — SHIPPED (drift residual deferred to M7, see `.planning/SIDEQUESTS.md` SQ-0)
- [ ] **Phase 2: Cycle Context (M2)** - Ephemeral `CycleContext` dataclass + factory + `cycle/show` CLI
- [ ] **Phase 3: Orchestrator & Mandate (M3)** - Reconciliation gate, mandate validation, dispatch guard
- [ ] **Phase 4: ETF Analyst Pool (M4)** - 6-analyst parallel council per ETF + Layer 2 tactic aggregation
- [ ] **Phase 5: Portfolio Synthesizer (M5)** - Target weight vector from tactic council outputs
- [ ] **Phase 6: Risk & Paper Execution (M6)** - Risk council + paper trade list, no live orders

## Phase Details

### Phase 1: Trade Ledger (M1)
**Goal**: Broker ground truth is ingested, reconciled, and queryable as an append-only ledger
**Depends on**: Nothing (first phase)
**Requirements**: LEDG-01, LEDG-02, LEDG-03, LEDG-04, LEDG-05, LEDG-06, LEDG-07, LEDG-08, LEDG-09, LEDG-10, DINT-01, DINT-02, DINT-03, DINT-04, ERRH-01, ERRH-02
**Success Criteria** (what must be TRUE):
  1. `ledger_pull` ingests trades from IBKR Flex and writes them to `ledger.db` idempotently
  2. `ledger_reconcile` produces a human-readable diff between ledger-derived and broker-reported positions
  3. `ledger.db` rejects any `UPDATE` on core tables; corrections require compensating rows
  4. FIFO lot tracking derives open positions matching broker-reported positions within tolerance
**Plans**: Complete

### Phase 2: Cycle Context (M2)
**Goal**: A single ephemeral `CycleContext` can be assembled for any date and inspected via CLI before any agent runs
**Depends on**: Phase 1
**Requirements**: CYCL-01, CYCL-02, CYCL-03, CYCL-04, CYCL-05, CYCL-06, CYCL-07, CYCL-08, CYCL-09, CYCL-10, ERRH-03, ERRH-05
**Success Criteria** (what must be TRUE):
  1. `build_cycle_context(as_of_date)` returns a `CycleContext` with portfolio positions, prices, memory stub, and `reconciled` flag — no external state required
  2. `cycle/show` CLI prints reconciliation status, position count, portfolio NAV, and price cache coverage for any given date
  3. `cycle/show` exits with code 1 when `reconciled=False`
  4. `PriceCache` fetches each symbol at most once per process and logs a warning (not exception) for missing prices
  5. `reconciled=False` does not raise — context is returned and the caller decides what to do
**Plans**: 3 plans

Plans:
- [x] 02-01-PLAN.md — `CycleContext` dataclass + `build_cycle_context` factory + 3 ledger_store readers (`cycle/context.py`)
- [x] 02-02-PLAN.md — `PriceCache` with per-(symbol, as_of_date) memoization over `load_ohlcv` (`cycle/prices.py`)
- [x] 02-03-PLAN.md — `cycle/show` Typer CLI + lift `_resolve_account`/`_fmt_eur`/`_fmt_qty` to `cli/utils.py`

### Phase 3: Orchestrator & Mandate (M3)
**Goal**: The orchestrator enforces the reconciliation gate and mandate rules before dispatching any agent
**Depends on**: Phase 2
**Requirements**: ORCH-01, ORCH-02, ORCH-03, ORCH-04, ORCH-05, ERRH-04
**Success Criteria** (what must be TRUE):
  1. Orchestrator run with `reconciled=False` halts before any agent is dispatched and logs the reason
  2. Dry-run mode verifies ledger + context health without consuming LLM tokens
  3. Mandate validation rejects a run when `PortfolioContext` is empty or `as_of_date` is not a business day
  4. Every orchestrator run records cycle start, reconciliation status, and dispatch decision in `analyses.db`
**Plans**: TBD

Plans:
- [ ] 03-01: Orchestrator skeleton + `CycleContext` injection + reconciliation gate
- [ ] 03-02: Mandate validation + dry-run mode + `analyses.db` audit logging

### Phase 4: ETF Analyst Pool (M4)
**Goal**: Each ETF in the portfolio is evaluated by six parallel analyst agents whose views are aggregated by a tactic council
**Depends on**: Phase 3
**Requirements**: ETFA-01, ETFA-02, ETFA-03, ETFA-04, ETFA-05, ETFA-06
**Success Criteria** (what must be TRUE):
  1. For each portfolio ETF, six analyst agents (Holdings, Flows, Macro, Technical, Cost, Factor) run in parallel and produce a structured view + confidence score
  2. Technical analyst reads prices exclusively from `CycleContext.prices` — no independent fetch
  3. Tactic council aggregates six per-ETF views into a single ETF-level recommendation persisted to `analyses.db`
  4. A single analyst failure records `None` for that view and the council proceeds without it
**Plans**: TBD

Plans:
- [ ] 04-01: Six analyst agent nodes (LangGraph parallel branches)
- [ ] 04-02: Layer 2 tactic council aggregation + `analyses.db` persistence

### Phase 5: Portfolio Synthesizer (M5)
**Goal**: Tactic council outputs are blended into a single target weight vector with confidence scores
**Depends on**: Phase 4
**Requirements**: SYNT-01, SYNT-02, SYNT-03, SYNT-04, SYNT-05
**Success Criteria** (what must be TRUE):
  1. Synthesizer reads council outputs for `cycle_date` from `analyses.db` and produces `{symbol: weight}` summing to ≤ 1.0
  2. Each weight is accompanied by a confidence score derived from analyst agreement
  3. Synthesizer refuses to produce a weight vector if fewer than half the portfolio's ETFs have council outputs
  4. Target weight vector is persisted to `analyses.db` with `cycle_date`
**Plans**: TBD

Plans:
- [ ] 05-01: Synthesizer agent + weight blending + confidence derivation + persistence

### Phase 6: Risk & Paper Execution (M6)
**Goal**: Target weights pass a risk council, producing a human- and machine-readable paper trade list — no live orders
**Depends on**: Phase 5
**Requirements**: EXEC-01, EXEC-02, EXEC-03, EXEC-04, EXEC-05
**Success Criteria** (what must be TRUE):
  1. Risk council evaluates target weights against mandate constraints (concentration, asset class bounds) and flags violations
  2. Execution agent computes a signed rebalancing delta `{symbol: quantity}` from current positions to target weights
  3. Trade list is output as human-readable text and machine-readable JSON with symbol, direction, quantity, and EUR notional
  4. No order placement exists in M6 — explicitly blocked; `analyses.db` records status as `paper`
**Plans**: TBD

Plans:
- [ ] 06-01: Risk council (3-debater + judge) + `TradeListValidator`
- [ ] 06-02: Execution agent + JSON/text trade list output + paper persistence

## Progress

**Execution Order:** 1 → 2 → 3 → 4 → 5 → 6

| Phase | Plans Complete | Status | Completed |
|-------|----------------|--------|-----------|
| 1. Trade Ledger (M1) | -/- | Complete | 2026-05-08 |
| 2. Cycle Context (M2) | 0/3 | Planning complete | - |
| 3. Orchestrator & Mandate (M3) | 0/2 | Not started | - |
| 4. ETF Analyst Pool (M4) | 0/2 | Not started | - |
| 5. Portfolio Synthesizer (M5) | 0/1 | Not started | - |
| 6. Risk & Paper Execution (M6) | 0/2 | Not started | - |
