# M1 — Trade Ledger

**Status**: ✅ shipped (2026-05-08)
**Branch**: `feature/m1-trade-ledger`
**Graph community**: 17 (Ledger Store SQLite), 18 (Position Snapshot Replay), 22 (Ledger Position Reconcile), 24 (Flex Pull CLI), 28 (Activity CSV Backfill CLI), 5 (IBKR Flex Parser & Schemas)

## Purpose

Append-only ground truth of every execution, position, cash flow, and corporate action in the IBKR account. Every upper layer reads from this.

## Verification (live)

597 trades + 5,020 instruments + 3,588 FX rates pulled from live IBKR Flex Web Service; 63/64 positions reconcile clean against broker OpenPositions on 2026-05-08; single residual is a documented CSV-bootstrap limitation (Magallanes mutual fund opening balance).

## Implementation

### Data source

IBKR Flex Web Service. Read-only HTTPS API. Token + query ID authentication, no login flow. Three pre-saved Flex Queries are configured user-side in IBKR Account Management:

- **TCF (Trade Confirmation Flex)** — per-execution rows. Period locked to "Today" by IBKR.
- **Activity Flex Daily** — Last Business Day positions, cash, corp actions, FX rates.
- **Activity Flex YTD** — Year-to-date snapshot for one-time historical seed.

See [`docs/setup/IBKR-SETUP.md`](../setup/IBKR-SETUP.md) for the user-side setup that has already been done.

### Fallback path

Activity Statement CSV exports (samples in `IBKR-Sample/`) for periods that predate the Flex token. Lossy but seeds history.

### Storage

Separate SQLite DB at `~/.tradingagents/db/ledger.db`, isolated from the research DB (`analyses.db`). Append-only; corrections happen via compensating rows, not UPDATEs.

### Tables

- `ledger_trades` — every execution. PK `(account_id, ib_exec_id)`.
- `ledger_corporate_actions` — splits, spinoffs, dividends, mergers.
- `ledger_cash_flows` — deposits, withdrawals, interest, withholding.
- `flex_pulls` — audit log of every Flex round-trip with raw-XML SHA256.
- `instruments` — ConID → symbol + ISIN + listing-exchange map.
- `fx_rates_daily` — daily currency rates from Activity pulls.
- `positions_snapshot` — derived materialized view, one row per (as-of-date, account, conid).
- `reconciliation_log` — diffs between ledger-derived and broker-reported positions.

### Append-only invariant

No `UPDATE` statements anywhere in `ledger_store.py`. Only `INSERT OR IGNORE` for source tables; `positions_snapshot` and `fx_rates_daily` are truncate-and-rebuild materialized views.

### Cost basis

FIFO lot tracking. Native currency cost basis preserved alongside base currency at-trade-time. FX-to-base captured per trade and never re-applied.

## Code map

| Layer | File | Role |
|-------|------|------|
| Connector | `tradingagents/dataflows/ibkr/flex_client.py` | HTTPS round-trip to `gdcdyn.interactivebrokers.com`. Two-step protocol: `SendRequest` → ReferenceCode → `GetStatement` → XML. Polls until ready. |
| Parser (live) | `tradingagents/dataflows/ibkr/flex_parser.py` | XML → typed models. Two entrypoints: `parse_tcf_xml`, `parse_activity_xml`. |
| Parser (bootstrap) | `tradingagents/dataflows/ibkr/activity_csv_parser.py` | Activity Statement CSV → typed models. Joins Symbol→ConID via Financial Instrument Information section. |
| Models | `tradingagents/dataflows/ibkr/models.py` | `TradeRow`, `CorporateAction`, `CashFlow`, `Position`, `FxRate`, `InstrumentInfo`, `FlexPullResult`. |
| Storage | `tradingagents/storage/ledger_store.py` | Schema init, writers, queries. Idempotent. |
| Position derivation | `tradingagents/storage/positions.py` | FIFO replay → `positions_snapshot`. |
| Reconciliation | `tradingagents/storage/reconcile.py` | Ledger-derived vs broker-reported positions diff. Loud-fail on `BLOCKER`. |
| CLI: live pull | `tradingagents/storage/ledger_pull.py` | `python -m ... ledger_pull --kind tcf\|activity-daily\|activity-ytd`. |
| CLI: bootstrap | `tradingagents/storage/ledger_backfill_csv.py` | `python -m ... ledger_backfill_csv --path IBKR-Sample/`. |
| CLI: snapshot | `tradingagents/storage/ledger_snapshot.py` | `python -m ... ledger_snapshot --account U... --as-of YYYY-MM-DD`. |
| CLI: reconcile | `tradingagents/storage/ledger_reconcile.py` | `python -m ... ledger_reconcile --account U... --as-of ... --from-pull RUN_ID`. |

## Configuration

Env vars (see `.env.example` and [`docs/setup/IBKR-SETUP.md`](../setup/IBKR-SETUP.md)):

`IBKR_FLEX_TOKEN`, `IBKR_FLEX_QUERY_ID_TCF`, `IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY`, `IBKR_FLEX_QUERY_ID_ACTIVITY_YTD`, optionally `TRADINGAGENTS_LEDGER_DB_PATH`, `TRADINGAGENTS_LEDGER_XML_DIR`.

## Daily operational flow

Manual today; M8 will schedule it.

```
ledger_pull --kind tcf              # today's executions
ledger_pull --kind activity-daily   # yesterday's positions + FX
ledger_snapshot --as-of YYYY-MM-DD  # rebuild FIFO snapshot
ledger_reconcile --as-of YYYY-MM-DD --from-pull <activity_run_id>
                                    # blocker => CycleContext.reconciled = False
```

## Verification status (live)

- Schema init clean (8 tables, user_version=1).
- CSV bootstrap idempotent (re-run → 0 new rows).
- Live YTD pull against account `U12126276`: 597 trades, 5,020 instruments, 3,588 FX rates persisted with raw-XML audit trail in `~/.tradingagents/ledger/flex_xml/`.
- 63/64 positions reconcile clean for 2026-05-08 (0 INFO, 1 BLOCKER — Magallanes mutual fund opening balance pre-dates the Flex token).
- Per-trade fields populated by live Flex pulls: `trade_dt`, `quantity_signed`, `trade_price`, `proceeds`, `ib_commission`, `fx_rate_to_base`, `currency`, `asset_class`, `isin`, `listing_exchange`, `buy_sell`, `open_close`. Settle date is in TCF (first observed pull was a Saturday so empty; populates on next trading day). `lot_id` is not exposed by IBKR's TCF; FIFO replay derives positions from `open_close` + chronological order. Per-trade taxes are not on the trade row by IBKR design — they appear in `ledger_cash_flows` as `WITHHOLDING_TAX` rows.

## Failure modes

- Flex token expired or revoked → `flex_client` raises `FlexError`, `flex_pulls.status = error`, no rows written.
- Statement not yet ready (HTTP 200 with `Status=Warn ErrorCode=1019`) → `flex_client` polls with backoff, default ~1 minute.
- Reconciliation BLOCKER → `ledger_reconcile` exits non-zero and writes BLOCKER rows; M2 `build_cycle_context` returns a `CycleContext` with `reconciled=False`, and the M3 orchestrator refuses to dispatch agents on it.
- Parser encounters malformed row → log + skip, do not abort the pull. Per-row resilience.

## Where to look when something breaks

- Pull fails → `~/.tradingagents/ledger/flex_xml/<run_id>.xml` (raw response) + `flex_pulls.error_message`.
- Ledger looks wrong → `sqlite3 ~/.tradingagents/db/ledger.db "SELECT * FROM ledger_trades WHERE symbol = '...'"`.
- Position snapshot disagrees with IBKR → `reconciliation_log` rows for the as-of date; root cause is usually a missed corporate action or a CSV-bootstrap gap.
- Flex query returning no data → re-check the query in IBKR Account Management; it's user-configured and can be edited mid-flight.
