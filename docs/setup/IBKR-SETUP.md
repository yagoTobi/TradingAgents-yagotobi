# IBKR Flex Web Service — Setup & Security

This document covers everything needed to wire the M1 trade-ledger ingestion to a live IBKR account: where to obtain the token, how to configure the three Flex Queries, how to test the round-trip, and the security model.

The user-side Flex Queries for account `U12126276` (IBKR Ireland, base currency EUR) have already been configured. What remains is generating the token, capturing the three query IDs, and exporting them to `.env`.

## What we are connecting to

The **IBKR Flex Web Service** is a read-only HTTPS API. It does **not** require interactive login, OAuth, or 2FA. Authentication is a single bearer token + a numeric query ID. IBKR endpoints used:

```
https://gdcdyn.interactivebrokers.com/Universal/servlet/FlexStatementService.SendRequest
https://gdcdyn.interactivebrokers.com/Universal/servlet/FlexStatementService.GetStatement
```

The protocol is two-step:

```
ledger_pull → SendRequest(token, queryId) → ReferenceCode
            → GetStatement(token, ReferenceCode) → XML
```

Polling is automatic when IBKR replies "statement still generating" (HTTP 200 with `Status=Warn ErrorCode=1019`).

## Step 1 — Confirm the three Flex Queries exist

Already done. For the record, the queries are configured in IBKR Account Management at:

> Reports → Flex Queries

Three queries are saved:

| Query | Purpose | Period | Format |
|-------|---------|--------|--------|
| Trade Confirmation Flex (TCF) | Per-execution trade ledger (richest fields) | **Today** (locked by IBKR) | XML |
| Activity Flex Daily | Yesterday's positions, cash, corp actions, FX rates | Last Business Day | XML |
| Activity Flex YTD | One-time historical seed | Year to Date | XML |

Each query's settings (sections ticked, date format, audit-trail flags, etc.) are documented in `docs/ROADMAP.md` under M1 and were applied during the user-side setup.

## Step 2 — Generate the Flex Web Service token

1. Log into [Account Management](https://www.interactivebrokers.co.uk/sso/Login) (the same portal used to create the queries).
2. Navigate: **Settings → Account Settings → Flex Web Service** (sometimes shown as "Settings → User Settings → Flex Web Service" depending on account type).
3. Click **Configure** (the gear icon) on the Flex Web Service row.
4. Toggle the service **On**.
5. Set an **IP restriction** if running from a fixed IP (recommended). Otherwise leave open and rely on the token alone.
6. Click **Save**. IBKR generates the token and displays it once.
7. Copy the token immediately. It will not be shown again — only regenerated.

The token is a long alphanumeric string. Treat it like a password.

## Step 3 — Capture the three Query IDs

In **Reports → Flex Queries**, each saved query has a numeric ID column. Note the three IDs corresponding to:

- TCF
- Activity Flex Daily
- Activity Flex YTD

These are non-sensitive — knowing a query ID without the token is useless.

## Step 4 — Populate `.env`

The repo's `.env` file is gitignored (line 151 of `.gitignore`) — secrets stay local.

Open `.env` and fill in:

```dotenv
IBKR_FLEX_TOKEN=<token-from-step-2>
IBKR_FLEX_QUERY_ID_TCF=<integer-from-step-3>
IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY=<integer-from-step-3>
IBKR_FLEX_QUERY_ID_ACTIVITY_YTD=<integer-from-step-3>
```

The ledger CLIs (`ledger_pull`, `ledger_backfill_csv`, `ledger_snapshot`, `ledger_reconcile`) call `load_dotenv()` at import time, so any of them will pick these up automatically.

## Step 5 — Smoke test the connection

The smallest test is a **dry-run pull** of any one query. Dry-run fetches and parses but skips the DB write:

```bash
uv run python -m tradingagents.storage.ledger_pull --kind activity-daily --dry-run --verbose
```

Successful output looks like:

```
INFO ... Flex SendRequest token=2120…3690 query_id=1234567
fetched run_id=flex_1234567_1714000000_abc12345 sha256=abc12345…
parsed: trades=12 corp_actions=0 cash_flows=3 positions=46 fx_rates=18 instruments=63
dry run — skipping DB write
```

Common failures and fixes:

| Symptom | Cause | Fix |
|---------|-------|-----|
| `IBKR_FLEX_TOKEN not set` | env not loaded | Confirm `.env` is in repo root and CLI is run from there. |
| `SendRequest failed: status=Fail code=1006 …` | Token invalid/expired | Regenerate at Settings → Flex Web Service. |
| `SendRequest failed: status=Fail code=1009 …` | Query ID wrong or query disabled | Re-check ID in Reports → Flex Queries. |
| `SendRequest failed: status=Fail code=1011 …` | IP restriction blocking | Add current public IP to query's IP allowlist or remove restriction. |
| `Statement not ready after 12 attempts` | Statement generation slow | Re-run; pass `--verbose` to see polling. Increase wait via `flex_client.DEFAULT_MAX_POLL_ATTEMPTS` if persistent. |
| `parsed: trades=0 ...` | Query returned an empty period (TCF on a non-trading day, etc.) | Expected behaviour. |

## Step 6 — First real pulls

Once dry-run succeeds, do the real ingestion in this order:

```bash
# 1) Bootstrap pre-token history from CSV exports (one-time)
uv run python -m tradingagents.storage.ledger_backfill_csv --path IBKR-Sample/

# 2) Year-to-date seed via Flex Web Service (one-time)
uv run python -m tradingagents.storage.ledger_pull --kind activity-ytd

# 3) Today's executions
uv run python -m tradingagents.storage.ledger_pull --kind tcf

# 4) Daily reconciliation source
uv run python -m tradingagents.storage.ledger_pull --kind activity-daily

# 5) Build snapshot for an as-of date
uv run python -m tradingagents.storage.ledger_snapshot --account U12126276 --as-of 2026-05-09

# 6) Reconcile against the broker-reported positions in the latest activity-daily pull
ACTIVITY_RUN_ID=$(sqlite3 ~/.tradingagents/db/ledger.db \
  "SELECT run_id FROM flex_pulls WHERE query_id = $IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY ORDER BY pulled_at DESC LIMIT 1")
uv run python -m tradingagents.storage.ledger_reconcile \
  --account U12126276 --as-of 2026-05-09 --from-pull "$ACTIVITY_RUN_ID"
```

If reconciliation reports `BLOCKER=0`, the ledger is in sync with the broker.

## Step 7 — Daily cadence (manual today, scheduled in M8)

Until M8 (Cycle Cadence) ships, run this script manually after market close each trading day, or wire it into cron:

```bash
#!/usr/bin/env bash
set -euo pipefail
cd ~/Documents/Code/GitHub/Projects/TradingAgents-yagotobi

uv run python -m tradingagents.storage.ledger_pull --kind tcf
uv run python -m tradingagents.storage.ledger_pull --kind activity-daily

ASOF=$(date -u +%Y-%m-%d)
uv run python -m tradingagents.storage.ledger_snapshot --account U12126276 --as-of "$ASOF"

ACTIVITY_RUN_ID=$(sqlite3 ~/.tradingagents/db/ledger.db \
  "SELECT run_id FROM flex_pulls WHERE query_id = $IBKR_FLEX_QUERY_ID_ACTIVITY_DAILY ORDER BY pulled_at DESC LIMIT 1")
uv run python -m tradingagents.storage.ledger_reconcile \
  --account U12126276 --as-of "$ASOF" --from-pull "$ACTIVITY_RUN_ID"
```

## Security model

### What the token can do

- **Read-only.** Cannot place trades, transfer funds, change account settings, or invoke any non-Flex API.
- **Scoped to the saved Flex Queries** on the issuing account. The token-holder cannot construct ad-hoc queries — only invoke the ones already configured.
- **Account-bound.** The token authenticates as your account; an attacker with the token can pull your statement history but cannot pivot to other accounts.

### What the token reveals if leaked

- All historical trades, positions, cash flows, dividends, taxes, and corporate actions covered by the saved queries.
- Account ID and base currency.

This is sensitive data (financial PII), but the token does **not** put assets at risk of being moved.

### How we protect it

| Surface | Practice |
|---------|----------|
| Storage | `.env` only. Confirmed gitignored at `.gitignore:151`. Never committed. Never written to logs. |
| Logging | `flex_client._redact()` masks all but first-4 / last-4 chars: `2120…3690`. Verified in `flex_client.py:_send_request`. |
| Transit | HTTPS only to `gdcdyn.interactivebrokers.com`. Token sent as URL query param (per IBKR spec). |
| Process memory | Token lives in `os.environ` for the lifetime of a CLI invocation, then process exits. |
| Filesystem | Raw XML is persisted to `~/.tradingagents/ledger/flex_xml/`. The XML does **not** contain the token; only statement data. Safe to back up. |
| IP restriction | Optional but recommended if running from a fixed IP. Set in IBKR's Flex Web Service config. |

### Operational hygiene

- **Never paste the token into chat, screenshots, issues, or PRs.** If asked to share, share via password manager or encrypted channel.
- **Rotate on suspicion.** Regenerating the token in IBKR Account Settings invalidates the previous one immediately. Update `.env` and resume.
- **Use a separate token per environment.** When running in CI / a server, generate a dedicated token from Account Management rather than reusing the local-dev one.
- **Limit the IP allowlist** when the token will run from one server.
- **Audit access via `flex_pulls`.** Every pull is logged with timestamp, query_id, sha256, and run_id. If a pull appears that you did not initiate, regenerate the token.

### What to do if the token leaks

1. Regenerate immediately in IBKR Account Settings → Flex Web Service. The old token stops working at next regeneration.
2. Update `.env` with the new token.
3. Audit `flex_pulls` for unfamiliar `run_id`s in the leak window:
   ```bash
   sqlite3 ~/.tradingagents/db/ledger.db \
     "SELECT run_id, query_id, datetime(pulled_at, 'unixepoch'), status FROM flex_pulls ORDER BY pulled_at DESC;"
   ```
4. (Optional) Change account password and review IBKR's audit log.

The token is bounded harm — read-only, no fund movement — but financial-data exposure is still serious. Treat leaks as P1.

## Drift & Reconciliation

The ledger is built two ways: by **replaying `ledger_trades` through FIFO** (→ `positions_snapshot`), and by **trusting the `OpenPositions` section of an Activity Flex pull** (broker-of-truth). These two should agree. When they don't, that's *drift*.

### Why drift happens

The IBKR Flex Web Service has a **365-day lookback cap**. No query, no token tier removes it. Anything you bought before that window is **never delivered as a trade row** — only as a position. FIFO replay therefore can't reconstruct it. Common scenarios:

- Position purchased 2+ years ago — broker reports 732 shares, ledger shows 0 (no buy trade exists).
- CSV backfill covered only one year — broker reports more than ledger replay can derive.
- Symbol transferred in from another broker — IBKR has no buy trade for it at all.

### Inspecting drift

```bash
tradingagents ledger show drift             # diff vs latest activity pull
tradingagents ledger show drift --json      # machine-readable
tradingagents ledger show drift --date 2026-05-08
```

The output classifies each mismatched symbol with a likely cause: `no trades in ledger (pre-Flex purchase?)`, `trade history incomplete`, `broker only — no ledger trades`, `ledger only — broker doesn't report`.

### Fixing drift (in order of preference)

1. **Drop a multi-year Activity Statement CSV in `IBKR-Sample/`** and re-run `tradingagents/storage/ledger_backfill_csv.py`. Pull from IBKR Client Portal → Reports → Statements → Activity → custom date range covering pre-Flex history. Idempotent — natural keys collide and `INSERT OR IGNORE` skips duplicates.
2. **Manual opening-balance trade rows** with `source=manual` for orphan positions the CSV doesn't cover (M1 residual: any position not captured in the Flex history requires a manual seed row).
3. **Wait for M7** (`ib_async` via TWS / IB Gateway). The Flex 365-day cap goes away there — TWS exposes full account history.

### Operational guidance

Drift is **expected** for accounts older than ~1 year. The reconciliation flag (`reconciled=True/False`) only blocks orchestrator dispatch when integrity is broken, not when historical cost basis is incomplete. M2's `CycleContext` and M3's orchestrator both treat current broker positions as authoritative regardless of replay state — see `docs/ARCHITECTURE.md`.

For agent-level analysis (M4+), the broker `positions_snapshot` is the source of truth. Cost-basis accuracy from FIFO replay is only required when realized P/L attribution matters (M9 reflection, M10 backtest).

## Reference: file paths

- `.env` — local secrets (gitignored).
- `.env.example` — template (committed).
- `tradingagents/dataflows/ibkr/flex_client.py` — connector, redaction, polling.
- `tradingagents/storage/ledger_pull.py` — CLI entrypoint.
- `cli/ledger.py` — `tradingagents ledger {pull,snapshot,reconcile,refresh,show}` user-facing CLI.
- `~/.tradingagents/db/ledger.db` — append-only ledger.
- `~/.tradingagents/ledger/flex_xml/` — raw XML archive.
- `flex_pulls` table — per-pull audit trail.
