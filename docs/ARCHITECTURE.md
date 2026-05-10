# TradingAgents — Architecture

This is the global system reference. It explains what each subsystem does, how they fit together, and where each milestone from `Roadmap.md` plugs in. Update this file whenever a milestone lands or the design changes.

## What we are building

A fully-managed agentic portfolio system. Stocks **and** ETFs. Pulls broker truth from Interactive Brokers. Produces a rebalancing plan plus trade list per cycle. Today's TradingAgents codebase (single-asset, single-decision research pipeline) is the seed; the ten roadmap milestones expand it into the target system.

## Target architecture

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

Three concerns, separated:

1. **Data plane** — broker truth, market data, agent memory, snapshots. M1, M2 cover this.
2. **Agent plane** — per-asset analysis (stock, ETF), tactic council, synthesizer, risk, execution. M3–M6 cover this.
3. **Operations plane** — live API, scheduler, reflection, observability. M7–M10 cover this.

## Subsystem reference

### M1 — Trade Ledger ✅ shipped

Branch: `feature/m1-trade-ledger`. Verification: 597 trades + 5,020 instruments + 3,588 FX rates pulled from live IBKR Flex Web Service; 63/64 positions reconcile clean against broker OpenPositions on 2026-05-08; single residual is a documented CSV-bootstrap limitation (Magallanes mutual fund opening balance).



**Purpose.** Append-only ground truth of every execution, position, cash flow, and corporate action in the IBKR account. Every upper layer reads from this.

**Implementation.**

- **Data source.** IBKR Flex Web Service. Read-only HTTPS API. Token + query ID authentication, no login flow. Three pre-saved Flex Queries are configured user-side in IBKR Account Management:
  - **TCF (Trade Confirmation Flex)** — per-execution rows. Period locked to "Today" by IBKR.
  - **Activity Flex Daily** — Last Business Day positions, cash, corp actions, FX rates.
  - **Activity Flex YTD** — Year-to-date snapshot for one-time historical seed.
  See `docs/IBKR-SETUP.md` for the user-side setup that has already been done.
- **Fallback path.** Activity Statement CSV exports (samples in `IBKR-Sample/`) for periods that predate the Flex token. Lossy but seeds history.
- **Storage.** Separate SQLite DB at `~/.tradingagents/db/ledger.db`, isolated from the research DB (`analyses.db`). Append-only; corrections happen via compensating rows, not UPDATEs.
- **Tables.**
  - `ledger_trades` — every execution. PK `(account_id, ib_exec_id)`.
  - `ledger_corporate_actions` — splits, spinoffs, dividends, mergers.
  - `ledger_cash_flows` — deposits, withdrawals, interest, withholding.
  - `flex_pulls` — audit log of every Flex round-trip with raw-XML SHA256.
  - `instruments` — ConID → symbol + ISIN + listing-exchange map.
  - `fx_rates_daily` — daily currency rates from Activity pulls.
  - `positions_snapshot` — derived materialized view, one row per (as-of-date, account, conid).
  - `reconciliation_log` — diffs between ledger-derived and broker-reported positions.
- **Append-only invariant.** No `UPDATE` statements anywhere in `ledger_store.py`. Only `INSERT OR IGNORE` for source tables; `positions_snapshot` and `fx_rates_daily` are truncate-and-rebuild materialized views.
- **Cost basis.** FIFO lot tracking. Native currency cost basis preserved alongside base currency at-trade-time. FX-to-base captured per trade and never re-applied.

**Code map.**

| Layer | File | Role |
|-------|------|------|
| Connector | `tradingagents/dataflows/ibkr/flex_client.py` | HTTPS round-trip to `gdcdyn.interactivebrokers.com`. Two-step protocol: `SendRequest` → ReferenceCode → `GetStatement` → XML. Polls until ready. |
| Parser (live) | `tradingagents/dataflows/ibkr/flex_parser.py` | XML → typed models. Two entrypoints: `parse_tcf_xml`, `parse_activity_xml`. |
| Parser (bootstrap) | `tradingagents/dataflows/ibkr/activity_csv_parser.py` | Activity Statement CSV → typed models. Joins Symbol→ConID via Financial Instrument Information section. |
| Models | `tradingagents/dataflows/ibkr/models.py` | `TradeRow`, `CorporateAction`, `CashFlow`, `Position`, `FxRate`, `InstrumentInfo`, `FlexPullResult`. |
| Storage | `tradingagents/storage/ledger_store.py` | Schema init, writers, queries. Idempotent. |
| Position derivation | `tradingagents/storage/positions.py` | FIFO replay → `positions_snapshot`. |
| Reconciliation | `tradingagents/storage/reconcile.py` | Ledger-derived vs broker-reported positions diff. Loud-fail on `BLOCKER`. |
| CLI: live pull | `tradingagents/storage/ledger_pull.py` | `python -m ... ledger_pull --kind tcf|activity-daily|activity-ytd`. |
| CLI: bootstrap | `tradingagents/storage/ledger_backfill_csv.py` | `python -m ... ledger_backfill_csv --path IBKR-Sample/`. |
| CLI: snapshot | `tradingagents/storage/ledger_snapshot.py` | `python -m ... ledger_snapshot --account U... --as-of YYYY-MM-DD`. |
| CLI: reconcile | `tradingagents/storage/ledger_reconcile.py` | `python -m ... ledger_reconcile --account U... --as-of ... --from-pull RUN_ID`. |

**Configuration.** Env vars (see `.env.example` and `docs/IBKR-SETUP.md`):
`IBKR_FLEX_TOKEN`, `IBKR_FLEX_QUERY_ID_TCF`, `IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY`, `IBKR_FLEX_QUERY_ID_ACTIVITY_YTD`, optionally `TRADINGAGENTS_LEDGER_DB_PATH`, `TRADINGAGENTS_LEDGER_XML_DIR`.

**Daily operational flow** (manual today; M8 will schedule it):

```
ledger_pull --kind tcf              # today's executions
ledger_pull --kind activity-daily   # yesterday's positions + FX
ledger_snapshot --as-of YYYY-MM-DD  # rebuild FIFO snapshot
ledger_reconcile --as-of YYYY-MM-DD --from-pull <activity_run_id>
                                    # blocker => snapshot service refuses
```

**Verification status (live).**
- Schema init clean (8 tables, user_version=1).
- CSV bootstrap idempotent (re-run → 0 new rows).
- Live YTD pull against account `U12126276`: 597 trades, 5,020 instruments, 3,588 FX rates persisted with raw-XML audit trail in `~/.tradingagents/ledger/flex_xml/`.
- 63/64 positions reconcile clean for 2026-05-08 (0 INFO, 1 BLOCKER — Magallanes mutual fund opening balance pre-dates the Flex token).
- Per-trade fields populated by live Flex pulls: `trade_dt`, `quantity_signed`, `trade_price`, `proceeds`, `ib_commission`, `fx_rate_to_base`, `currency`, `asset_class`, `isin`, `listing_exchange`, `buy_sell`, `open_close`. Settle date is in TCF (first observed pull was a Saturday so empty; populates on next trading day). `lot_id` is not exposed by IBKR's TCF; FIFO replay derives positions from `open_close` + chronological order. Per-trade taxes are not on the trade row by IBKR design — they appear in `ledger_cash_flows` as `WITHHOLDING_TAX` rows.

### M2 — Snapshot Service [planned]

**Why it exists.** Agents in M3+ need a coherent view across four sources at one moment in time: the trade ledger (M1), market data (existing dataflows wrapped in a cache), agent memory (existing `analysis_store`), and broker-reported state (latest Activity Flex pull). Without a snapshot, each agent queries each source whenever it runs and the views drift apart, breaking determinism. With a snapshot, every agent in a cycle reads from the same `snapshot_id` — same inputs, same outputs, replayable from disk.

**What it bundles.**

- `portfolio_context` — holdings, cash, tax lots, mandate, risk budget. Derived from `positions_snapshot` + ledger.
- `market_data` — close prices, intraday quotes, factor exposures, regime indicators for held instruments and the candidate universe. Sourced from a new market-data cache layer wrapping `tradingagents/dataflows/{yfinance,alpha_vantage,eodhd,...}`.
- `agent_memory` — recent agent views, lessons learned, prior-cycle outcomes from `analysis_store.py`.
- `broker_state` — latest broker-reported positions and cash from the most recent Activity Flex pull, used as a final cross-check.
- `integrity` — flags showing the snapshot was built on reconciled data, prices are within the freshness window, no source missing.

**Contract sketch.**
- `snapshot_service.publish(as_of_date) → snapshot_id` — assembles the bundle, computes content hash, persists to a `snapshots` table + filesystem-canonical JSON. **Refuses to publish** if `reconciliation_log` has unresolved BLOCKER rows for the date.
- `snapshot_service.read(snapshot_id) → Snapshot` — typed accessor returning an immutable bundle.
- Market-data cache is the single fetch path for prices/factors during a cycle; agents never call vendors directly.

**This is the contract between the data plane (M1, M2) and the agent plane (M3+).** Layer 1 ETF analysts, the tactic council, the synthesizer, and risk/execution all read from snapshots, not from raw sources.

### M3 — Portfolio Context (Orchestrator) [planned]

**Purpose.** Materialize the orchestrator's portfolio context block — holdings, mandate, risk budget, cash, tax lots — fed from a snapshot. Skeleton orchestrator that loads context but does not yet dispatch agents.

### M4 — ETF Module (Layer 1 + 2) [planned]

**Purpose.** Per-ETF analyst pool emitting structured exposure reports, plus the tactic council that consumes them.

**Layer 1 analysts** (per ETF, parallel): Holdings (look-through), Flows & Premium, Macro/Regime, Technical, Cost & Structure, Factor.

**Layer 2 tactic council** (portfolio-level views, each emits target portfolio + confidence): Strategic, Tactical, Factor Tilt, Trend Follow, Carry/Yield, Risk Parity.

The existing single-asset pipeline (`tradingagents/agents/`, `tradingagents/graph/`) is reshaped here to emit *structured per-stock analysis* rather than decisions.

### M5 — Portfolio Synthesizer [planned]

**Purpose.** Blend tactic council outputs with current holdings + transaction costs into a single target weight vector. Conflict resolution between competing tactics.

### M6 — Risk & Execution (Paper) [planned]

**Purpose.** Risk council stress-tests the proposed portfolio (Aggressive / Neutral / Safe perspectives); execution agent produces a rebalancing plan + trade list with cost estimates. Paper-only — no orders sent.

### M7 — IBKR Live API [planned]

**Purpose.** Replace nightly Flex pull as ledger truth source with live TWS / IB Gateway via `ib_async`. Live fills, position events, real-time reconciliation. Live order submission gated behind explicit toggle.

### M8 — Cycle Cadence & Triggering [planned]

**Purpose.** Decide when the system runs. Calendar trigger? Drift threshold? Event-driven (large flow, regime shift, mandate breach)? Wires the daily flow above into a scheduler.

### M9 — Memory & Reflection Extension [planned]

**Purpose.** Cross-cycle learning over portfolio outcomes (not just per-stock), feeding back into agent memory.

### M10 — Observability & Quality [planned]

**Purpose.** Eval harness for portfolio decisions. Metrics, dashboards, alerting on drift / tracking error / mandate breaches. Backtest harness against historical ledger.

## Cross-cutting concerns

### Storage isolation

Two SQLite DBs:

- `~/.tradingagents/db/analyses.db` — research run index (M0 / pre-existing). Read/write churn from agent runs. Overwriting rows here is fine.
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

- Flex token expired or revoked → `flex_client` raises `FlexError`, `flex_pulls.status = error`, no rows written.
- Statement not yet ready (HTTP 200 with `Status=Warn ErrorCode=1019`) → `flex_client` polls with backoff, default ~1 minute.
- Reconciliation BLOCKER → `ledger_reconcile` exits non-zero and writes BLOCKER rows; M2 snapshot service refuses to publish until resolved.
- Parser encounters malformed row → log + skip, do not abort the pull. Per-row resilience.

### Security model

The IBKR Flex token is a **read-only** bearer credential scoped to Flex Queries:

- Cannot place trades. Cannot transfer funds. Cannot modify the account.
- Can only invoke pre-saved Flex Queries against the issuing account.
- HTTPS only — token sent as URL query param to IBKR (`gdcdyn.interactivebrokers.com`).
- Lives in `.env` (gitignored). Logged redacted (`abc1…xyz4`), never in full.
- Rotation: regenerate token in IBKR Account Settings; old token invalidated on next regeneration. Update `.env` and re-run.
- Threat model: leak of token allows an attacker to read your statement history. Bad, but not catastrophic — they cannot move funds or place trades.

See `docs/IBKR-SETUP.md` for full security guidance.

## Where things live

```
TradingAgents-yagotobi/
├── Roadmap.md                       # M1–M10 milestone scoping (durable)
├── docs/
│   ├── ARCHITECTURE.md              # this file — global system reference
│   └── IBKR-SETUP.md                # token + query ID setup, security notes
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

- Pull fails → `~/.tradingagents/ledger/flex_xml/<run_id>.xml` (raw response) + `flex_pulls.error_message`.
- Ledger looks wrong → `sqlite3 ~/.tradingagents/db/ledger.db "SELECT * FROM ledger_trades WHERE symbol = '...'"`.
- Snapshot disagrees with IBKR → `reconciliation_log` rows for the as-of date; root cause is usually a missed corporate action or a CSV-bootstrap gap.
- Flex query returning no data → re-check the query in IBKR Account Management; it's user-configured and can be edited mid-flight.

## Living document

This file is the single source of truth for "how does the system fit together." Update it when:

- A milestone lands (mark ✅, summarize what shipped, link to its plan in `.planning/`).
- A subsystem changes its public contract.
- A new env var, table, or CLI is added.
- A failure-mode worth remembering shows up in production.
