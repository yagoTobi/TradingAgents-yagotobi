# TradingAgents — Architecture

This is the global system reference. It explains what each subsystem does, how they fit together, and where each milestone from `docs/ROADMAP.md` plugs in. Update this file whenever a milestone lands or the design changes.

## What we are building

A fully-managed agentic portfolio system. Stocks **and** ETFs. Pulls broker truth from Interactive Brokers. Produces a rebalancing plan plus trade list per cycle. Today's TradingAgents codebase (single-asset, single-decision research pipeline) is the seed; six roadmap milestones (M1–M6, see [`ROADMAP.md`](ROADMAP.md)) expand it into the v1 data+agent MVP. Live broker, scheduling, reflection, and observability are explicit deferred work — listed under [Beyond v1](#beyond-v1) below, not yet milestone-scoped.

## Target architecture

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

**Why this shape (KISS).** The original sketch imagined a four-source "Snapshot Service" with hash-addressable, immutable, persisted bundles. For one user, one account, one cycle a day, that is over-engineered. We need (1) coherence within a cycle, (2) a safety gate that refuses to dispatch agents on bad data, and (3) a price cache so 12+ Layer-1 ETF analysts don't each re-hit yfinance. That is a small dataclass plus a memoizing fetcher, not a service. When a real consumer needs to replay a past cycle (M9 reflection or M10 backtest harness), we promote `CycleContext` from ephemeral-per-process to versioned-per-cycle then. Could even spin out as its own project. For now, KISS.

Three concerns, separated:

1. **Data plane** — broker truth (M1) and per-cycle assembly (M2). Cycle context is ephemeral; the ledger is the only persisted truth.
2. **Agent plane** — per-asset analysis (stock, ETF), tactic council, synthesizer, risk, execution. M3–M6 cover this.
3. **Operations plane** — live API, scheduler, reflection, observability. Not in v1; see [Beyond v1](#beyond-v1).

## Subsystem reference

### M1 — Trade Ledger ✅ shipped

Branch: `feature/m1-trade-ledger`. Append-only IBKR ground truth: trades, positions, cash flows, corporate actions, FX rates. Live-verified with 597 trades and 63/64 positions reconciling clean.

**See [`docs/subsystems/M1-LEDGER.md`](subsystems/M1-LEDGER.md) for the full subsystem reference** — code map, tables, CLIs, failure modes.

### M2 — Cycle Context (KISS) [planned]

**Why it exists.** Agents in M3+ need a coherent view across the data sources at one moment in time. If each agent queries each source whenever it runs, the views drift — one sees Tuesday's prices, another sees Wednesday's positions, and decisions are made on inconsistent data. The fix: one assembled object per cycle that every agent reads from. Coherence within a cycle, plus a safety gate against bad data, plus a price cache. That's the entire job.

**Why not a full Snapshot Service yet.** The earlier framing had hash-addressable bundles, a `snapshots` table, persisted JSON, and replay-from-disk. For one user, one cycle a day, that is premature. We do not yet have a consumer that needs replay. The realistic candidates are post-v1 reflection (cross-cycle learning) and a backtest harness — when those show up under [Beyond v1](#beyond-v1), we promote `CycleContext` then. Until then, KISS.

**What it bundles.**

```python
@dataclass(frozen=True)
class CycleContext:
    as_of_date: str
    portfolio: PortfolioContext   # from ledger.db
    prices: PriceCache            # memoizing wrapper over dataflows
    memory: MemoryView            # read-through into analysis_store.py
    reconciled: bool              # safety flag — False blocks dispatch
```

- `portfolio` — read directly from `positions_snapshot` + `ledger_trades`. M1 already provides everything needed.
- `prices` — new thin layer wrapping `tradingagents/dataflows/{yfinance,alpha_vantage,eodhd,finnhub}` with per-cycle memoization on `(ticker, field)`. Single fetch path; agents never call vendors directly during a cycle.
- `memory` — straight read-through into the existing `analysis_store.py`. No new storage.
- `reconciled` — `True` iff `reconciliation_log` has zero unresolved `BLOCKER` rows for `as_of_date`. The M3 orchestrator (when it lands) refuses to dispatch agents when this is `False`.

**Contract sketch.**
- `build_cycle_context(as_of_date) -> CycleContext` — the factory. Pure assembly of existing data, no new persistence.
- `CycleContext` is **ephemeral per process**. Not hashed, not stored, not replayable. That is a feature: lifecycle is obvious, no stale-snapshot bugs.
- `tradingagents/cycle/show` CLI for human inspection of a freshly-built context.

**This is the contract between the data plane (M1, M2) and the agent plane (M3+).** Layer 1 ETF analysts, the tactic council, the synthesizer, and risk/execution all read from a single `CycleContext` instance per cycle, not from raw sources.

**Future direction.** When a consumer needs replay (post-v1 reflection feeding back into agent memory, or a backtest harness replaying historical cycles deterministically), we add: (a) content hashing of `CycleContext`, (b) a `cycle_snapshots` table keyed by hash, (c) filesystem-canonical JSON bundle on disk. That promotes the type from ephemeral to versioned without breaking any caller — the dataclass shape stays the same. This is left as an explicit deferred decision, not a forgotten one. See [Beyond v1](#beyond-v1).

### M3 — Portfolio Context (Orchestrator) [planned]

**Purpose.** Materialize the orchestrator's portfolio context block — holdings, mandate, risk budget, cash, tax lots — fed from `CycleContext`. Skeleton orchestrator that builds a `CycleContext`, validates it against the mandate, and refuses to dispatch when `cycle.reconciled is False`. Does not yet invoke agents.

### M4 — ETF Module (Layer 1 + 2) [planned]

**Purpose.** Per-ETF analyst pool emitting structured exposure reports, plus the tactic council that consumes them.

**Layer 1 analysts** (per ETF, parallel): Holdings (look-through), Flows & Premium, Macro/Regime, Technical, Cost & Structure, Factor.

**Layer 2 tactic council** (portfolio-level views, each emits target portfolio + confidence): Strategic, Tactical, Factor Tilt, Trend Follow, Carry/Yield, Risk Parity.

The existing single-asset pipeline (`tradingagents/agents/`, `tradingagents/graph/`) is reshaped here to emit *structured per-stock analysis* rather than decisions.

### M5 — Portfolio Synthesizer [planned]

**Purpose.** Blend tactic council outputs with current holdings + transaction costs into a single target weight vector. Conflict resolution between competing tactics.

### M6 — Risk & Execution (Paper) [planned]

**Purpose.** Risk council stress-tests the proposed portfolio (Aggressive / Neutral / Safe perspectives); execution agent produces a rebalancing plan + trade list with cost estimates. Paper-only — no orders sent.

## Beyond v1

These are explicit deferred concerns, not yet milestone-scoped in [`ROADMAP.md`](ROADMAP.md). Listed here so they are not forgotten and so v1 design choices keep the door open.

- **Live IBKR API.** Replace nightly Flex pull as ledger truth source with live TWS / IB Gateway via `ib_async`. Live fills, position events, real-time reconciliation. Live order submission gated behind explicit toggle. (SQ-0 drift residual is the first symptom this would solve.)
- **Cycle cadence & triggering.** Decide when the system runs. Calendar trigger, drift threshold, or event-driven (large flow, regime shift, mandate breach). Wires the daily flow into a scheduler.
- **Memory & reflection extension.** Cross-cycle learning over portfolio outcomes (not just per-stock), feeding back into agent memory. First realistic consumer of a versioned `CycleContext`.
- **Observability & quality.** Eval harness for portfolio decisions. Metrics, dashboards, alerting on drift / tracking error / mandate breaches. Backtest harness against historical ledger. Second realistic consumer of versioned `CycleContext`.

## Cross-cutting concerns

### Storage isolation

Two SQLite DBs:

- `~/.tradingagents/db/analyses.db` — research run index (pre-existing upstream). Read/write churn from agent runs. Overwriting rows here is fine.
- `~/.tradingagents/db/ledger.db` — broker-of-truth ledger. Append-only. Audit-sensitive. Mutations require compensating rows, not UPDATEs.

Separation limits blast radius. A bug in agent code cannot corrupt the ledger; a ledger-schema migration cannot break agent runs.

### Filesystem-canonical raw data

Every Flex pull persists the raw XML at `~/.tradingagents/ledger/flex_xml/{run_id}.xml` with SHA256 recorded in `flex_pulls`. The DB is an *index* over the filesystem, never the only copy. Re-parsing an old pull is always possible; if the parser improves, we can replay history from the on-disk XML.

### Idempotency contracts

| Subsystem | Key | Mechanism |
|-----------|-----|-----------|
| Trades | `(account_id, ib_exec_id)` | `INSERT OR IGNORE` |
| Corporate actions | `(account_id, con_id, ex_date, action_type)` | `INSERT OR IGNORE` |
| Cash flows | broker-native id when present, else `(account, ccy, dt, amount, type)` | `INSERT OR IGNORE` |
| FX rates | `(date, ccy, base_ccy)` | `INSERT OR REPLACE` (rates can be revised) |
| Positions snapshot | `(as_of_date, account_id, con_id)` | DELETE + bulk INSERT |
| Flex pulls | `run_id` (composite of query_id + sha + epoch) | `INSERT OR REPLACE` |

A daily cron that pulls overlapping periods is safe — collisions are dropped, no duplication.

### Currency

All amounts persist twice when relevant: native currency at the trade, plus base currency using the FX rate captured at trade time. Re-FXing at snapshot time is forbidden — it drifts cost basis. Base currency for the live account is EUR (IBKR Ireland).

### Failure modes

Subsystem-specific failure handling lives with each subsystem doc. M1 failure modes (Flex token expiry, statement-not-ready polling, reconciliation BLOCKER, parser resilience) are documented in [`subsystems/M1-LEDGER.md`](subsystems/M1-LEDGER.md).

### Security model

The IBKR Flex token is a **read-only** bearer credential scoped to Flex Queries:

- Cannot place trades. Cannot transfer funds. Cannot modify the account.
- Can only invoke pre-saved Flex Queries against the issuing account.
- HTTPS only — token sent as URL query param to IBKR (`gdcdyn.interactivebrokers.com`).
- Lives in `.env` (gitignored). Logged redacted (`abc1…xyz4`), never in full.
- Rotation: regenerate token in IBKR Account Settings; old token invalidated on next regeneration. Update `.env` and re-run.
- Threat model: leak of token allows an attacker to read your statement history. Bad, but not catastrophic — they cannot move funds or place trades.

See `docs/setup/IBKR-SETUP.md` for full security guidance.

## Where things live

```
TradingAgents-yagotobi/
├── docs/
│   ├── ROADMAP.md                   # M1–M6 milestone scoping (durable)
│   ├── ARCHITECTURE.md              # this file — global system reference
│   ├── MAINTAINABILITY-AUDIT.md     # fork-zoned codebase health audit
│   ├── ONBOARDING.md                # day-1 setup → first run → first Flex pull
│   ├── subsystems/                  # per-subsystem deep dives
│   └── setup/IBKR-SETUP.md          # token + query ID setup, security notes
├── .env.example                     # all env-var slots (committed)
├── .env                             # actual secrets (gitignored)
├── IBKR-Sample/                     # historical Activity Statement CSVs (bootstrap fixtures)
├── tradingagents/
│   ├── default_config.py            # central config; reads env vars
│   ├── dataflows/
│   │   ├── ibkr/                    # M1 IBKR ingestion
│   │   │   ├── flex_client.py
│   │   │   ├── flex_parser.py
│   │   │   ├── activity_csv_parser.py
│   │   │   └── models.py
│   │   └── ... (alpha_vantage, eodhd, finnhub, yfinance, ...)  # market-data vendors
│   ├── storage/
│   │   ├── analysis_store.py        # research run index (analyses.db)
│   │   ├── ledger_store.py          # M1 ledger (ledger.db) — append-only
│   │   ├── positions.py             # FIFO replay
│   │   ├── reconcile.py             # diff
│   │   ├── ledger_pull.py           # CLI: Flex Web Service round-trip
│   │   ├── ledger_backfill_csv.py   # CLI: bootstrap from CSV
│   │   ├── ledger_snapshot.py       # CLI: rebuild positions
│   │   └── ledger_reconcile.py      # CLI: ledger vs broker
│   ├── agents/                      # single-asset pipeline (paper). Reshaped in M4.
│   ├── graph/                       # LangGraph wiring for the paper pipeline
│   └── llm_clients/
├── ~/.tradingagents/                # user-data root (env-overridable)
│   ├── db/
│   │   ├── analyses.db              # research runs
│   │   └── ledger.db                # broker-of-truth ledger
│   ├── ledger/flex_xml/             # raw Flex XML per pull, sha256-audited
│   ├── logs/                        # research run reports
│   └── cache/                       # market-data cache
└── ...
```

## Conventions

- **Stdlib first.** sqlite3, csv, xml.etree — no SQLAlchemy, polars, lxml. Reduces dependency surface; the broker integration must be boring.
- **Filesystem-canonical, DB-indexed.** Both for analyses and ledger. The DB can always be rebuilt from disk.
- **Env vars over config files.** Secrets live in `.env`. Non-secret defaults live in `tradingagents/default_config.py` and read env vars at import time.
- **No comments unless surprising.** This document and the per-milestone plans are where intent lives.
- **CLI per concern.** One module per CLI command. Each invokable as `python -m tradingagents.storage.<name>`. Cron-friendly.

## Where to look when something breaks

Subsystem docs each have a "Where to look when something breaks" section. Start there:

- M1 ledger / Flex pulls / reconciliation → [`subsystems/M1-LEDGER.md`](subsystems/M1-LEDGER.md).

## Living document

This file is the single source of truth for "how does the system fit together." Update it when:

- A milestone lands (mark ✅, summarize what shipped, link to its plan in `.omo/plans/`).
- A subsystem changes its public contract.
- A new env var, table, or CLI is added.
- A failure-mode worth remembering shows up in production.
