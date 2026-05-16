<!-- generated-by: gsd-doc-writer -->
# CLI

**Status**: shipped
**Graph communities**: 4 (CLI Run Loop & MessageBuffer), 10 (CLI User Selection), 17 (Ledger CLI + LedgerStore — same community since `cli/ledger.py` mounted), 24 (Flex Pull CLI), 28 (Activity CSV Backfill CLI)

## Purpose

The CLI is the primary interface to TradingAgents. The web UI (`tradingagents-web`) is a secondary read-only viewer over the same SQLite stores; every operational workflow — running an analysis, pulling broker data, rebuilding snapshots, reconciling positions, inspecting the ledger — is driven from the terminal.

There are two CLI families:

- **Interactive analysis CLI** — `tradingagents` (Typer app). Wizard-style prompts for ticker, date, analysts, LLM provider, and depth, then runs the multi-agent graph under a Rich live layout.
- **Ledger CLI** — `tradingagents ledger ...` Typer sub-app for the daily IBKR workflow (`pull`, `snapshot`, `reconcile`, `refresh`, `show {positions,trades,drift,summary}`). Each write subcommand delegates to the corresponding `tradingagents.storage.ledger_*` module's `main(argv)` so behavior is identical to the older `python -m` invocations, which remain supported.

## CLI surface map

| Command | Module | Purpose |
|---------|--------|---------|
| `tradingagents` | `cli.main:app` | Typer root app (entry point in `pyproject.toml [project.scripts]`). |
| `tradingagents analyze [TICKER]` | `cli.main.analyze` | Run a multi-agent analysis. Optional ticker positional skips the ticker prompt. |
| `tradingagents ledger pull [--kind ...]` | `cli.ledger.cmd_pull` | Pull Flex Query into `ledger.db`. Default: `tcf` + `activity-daily`. |
| `tradingagents ledger snapshot --as-of ...` | `cli.ledger.cmd_snapshot` | Rebuild `positions_snapshot` for one `(account, as-of)` via FIFO replay. |
| `tradingagents ledger reconcile --as-of ...` | `cli.ledger.cmd_reconcile` | Diff ledger-derived vs broker-reported positions. |
| `tradingagents ledger refresh [--as-of ...]` | `cli.ledger.cmd_refresh` | One-shot: pull → snapshot → reconcile (default `--as-of` is today). |
| `tradingagents ledger show positions` | `cli.ledger.show_positions` | Read-only: open positions from latest (or `--date`) snapshot. |
| `tradingagents ledger show trades` | `cli.ledger.show_trades` | Read-only: rows from `ledger_trades` with optional symbol/since/account filters. |
| `tradingagents ledger show drift` | `cli.ledger.show_drift` | Read-only: ledger-derived vs latest broker positions diff with cause hints. |
| `tradingagents ledger show summary` | `cli.ledger.show_summary` | One-screen overview: NAV (cost basis), allocation, last pull, last reconciliation. |
| `tradingagents-web` | `web.backend.main:start` | FastAPI server for the secondary web viewer. |
| `python -m tradingagents.storage.ledger_pull --kind tcf\|activity-daily\|activity-ytd` | `tradingagents/storage/ledger_pull.py` | Direct module entrypoint (still supported; cron-friendly). |
| `python -m tradingagents.storage.ledger_backfill_csv --path ...` | `tradingagents/storage/ledger_backfill_csv.py` | One-time bootstrap from Activity Statement CSVs. Not exposed via the `tradingagents ledger` sub-app — bootstrap is a deliberate one-shot operation. |
| `python -m tradingagents.storage.ledger_snapshot --account U... --as-of ...` | `tradingagents/storage/ledger_snapshot.py` | Direct module entrypoint. |
| `python -m tradingagents.storage.ledger_reconcile --account U... --as-of ... --from-pull RUN_ID` | `tradingagents/storage/ledger_reconcile.py` | Direct module entrypoint. |

The two `[project.scripts]` entries (`tradingagents`, `tradingagents-web`) are installed by `pip install -e .` against `pyproject.toml`.

## Interactive analysis CLI

`tradingagents analyze` is implemented in `cli/main.py`. The command body delegates to `run_analysis(checkpoint, preset_ticker, use_defaults)` (in `cli/runner.py`), which runs an eight-step prompt sequence in `get_user_selections()` and then streams the LangGraph run inside a Rich `Live` layout.

### Prompt flow (`cli/utils.py`)

`get_user_selections()` walks these prompts in order. Every step is skipped when `--default` is set; the first is also skipped when a positional ticker is supplied to `analyze`.

1. **Ticker symbol** — `get_ticker()` (`questionary.text`, validated non-empty, normalized to upper-case). Examples shown: `SPY, CNC.TO, 7203.T, 0700.HK`.
2. **Analysis date** — `get_analysis_date()`, validated against `YYYY-MM-DD` and rejected if in the future.
3. **Output language** — `ask_output_language()`, eleven presets (English, Chinese, Japanese, Korean, Hindi, Spanish, Portuguese, French, German, Arabic, Russian) plus a "Custom language" free-text option.
4. **Analyst team** — `select_analysts()`, multi-select checkbox over `AnalystType` (`market`, `social`, `news`, `fundamentals`). At least one is required.
5. **Research depth** — `select_research_depth()` returns `1` (Shallow), `3` (Medium), or `5` (Deep). The chosen integer is wired into `config["max_debate_rounds"]` and `config["max_risk_discuss_rounds"]`.
6. **LLM provider** — `select_llm_provider()`. Supported keys: `openai`, `google`, `anthropic`, `xai`, `deepseek`, `qwen`, `glm`, `openrouter`, `azure`, `bedrock`, `ollama`. Returns `(provider, base_url)`.
7. **Thinking agents** — `select_shallow_thinking_agent(provider)` and `select_deep_thinking_agent(provider)`. For OpenRouter the model list is fetched live from `https://openrouter.ai/api/v1/models`. For Azure the user types a deployment name. For everything else a curated list comes from `tradingagents.llm_clients.model_catalog.get_model_options(provider, mode)`.
8. **Provider-specific thinking config** — branches on the chosen provider:
   - `google` → `ask_gemini_thinking_config()` (`high` or `minimal`).
   - `openai` → `ask_openai_reasoning_effort()` (`medium`/`high`/`low`).
   - `anthropic` → `ask_anthropic_effort()` (`high`/`medium`/`low`).

Before the prompts, `get_user_selections()` prints the ASCII banner from `cli/static/welcome.txt` and calls `display_announcements()` (announcements fetched from `CLI_CONFIG["announcements_url"]` with a 1-second timeout; failure is silent).

### Run loop

After selections are collected, `run_analysis` builds a `DEFAULT_CONFIG.copy()` overlay, instantiates `TradingAgentsGraph(...)`, indexes the run via `record_run_started()` in the analysis SQLite store, and enters a `rich.live.Live` context that renders a four-pane layout (`create_layout()`):

- **Header** — green welcome panel.
- **Progress** — a `Table` driven by `MessageBuffer.agent_status`, grouped into Analyst Team, Research Team, Trading Team, Risk Management, and Portfolio Management. Pending agents are yellow, in-progress agents render a Rich spinner, completed agents are green.
- **Messages & Tools** — newest-first, capped at 12 visible rows; tool-call args are formatted by `format_tool_args()`.
- **Analysis** — Markdown render of the most recently updated report section.
- **Footer** — derived stats from `StatsCallbackHandler`: agents X/Y, LLM calls, tool calls, tokens in/out (formatted via `format_tokens`), USD cost (when computable), reports completed, and elapsed time.

The graph is streamed via `graph.graph.stream(init_agent_state, **args)`. `update_analyst_statuses()` advances each analyst from `pending` → `in_progress` → `completed` based on accumulated `report_sections`. Investment-debate, trading, and risk-debate state branches mirror the same pattern. After the stream ends, `graph._log_state()` writes the full state JSON, `record_run_completed()` finalizes the analysis row, then the user is prompted to save a `complete_report.md` and to display the full report on screen.

The `MessageBuffer` class is the single source of truth for live UI state. Its `init_for_analysis(selected_analysts)` builds `agent_status` and `report_sections` dynamically from the chosen analyst keys plus four fixed teams; `_processed_message_ids` deduplicates LangChain message IDs so a chunk replayed twice doesn't double-count.

### Ledger sub-app (`tradingagents ledger ...`)

`cli/ledger.py` defines a `ledger_app` Typer sub-app mounted onto the root via `app.add_typer(ledger_app, name="ledger")` at the bottom of `cli/main.py`. It opens `ledger.db` through the shared `tradingagents.storage.ledger_store.open_db()`. The graph confirms `cli/ledger.py` clusters in community 17 with `ledger_store.py` — the read commands query SQL directly, and the write commands delegate to the storage-layer `main(argv)` entrypoints to keep behavior identical to `python -m`.

**Account resolution.** Write commands resolve the account id in this order: `--account` flag → `IBKR_ACCOUNT_ID` env var → most-traded `account_id` inferred from `ledger_trades`. None of those resolving exits with code 2 and a loud red error so the user can never silently operate on the wrong account. Read commands accept `--account` as an optional filter only.

**Read commands** (`tradingagents ledger show ...`):

- `show positions [--date YYYY-MM-DD] [--account U...] [--top N] [--json]` — pulls from `positions_snapshot`, sorted by cost basis. Defaults to the latest snapshot date.
- `show trades [--symbol X] [--since YYYY-MM-DD] [--account U...] [--limit N] [--json]` — paged window over `ledger_trades`, default limit 50, newest first.
- `show drift [--date ...] [--account ...] [--json]` — re-parses the latest Activity Flex pull's `OpenPositions` against `positions_snapshot` and lists symbols where qty disagrees, with a cause hint (`broker only`, `ledger only`, `no trades in ledger (pre-Flex purchase?)`, `trade history incomplete`). Pure inspection; writes nothing.
- `show summary [--date ...] [--account ...] [--json]` — single-screen NAV (cost basis), allocation by asset class, last `flex_pulls` row, and reconciliation status for the date.

All four accept `--json` for programmatic consumption.

**Write commands** (delegated to storage-layer `main()` so flags map 1:1 with the `python -m` form):

- `pull [--kind {tcf|activity-daily|activity-ytd}] [--query-id N] [--dry-run] [-v]` — when `--kind` is omitted, pulls the daily set (`tcf` + `activity-daily`) by calling `_pull_kinds()` once.
- `snapshot --as-of YYYY-MM-DD [--account U...] [-v]` — invokes `tradingagents.storage.ledger_snapshot.main(argv)`.
- `reconcile --as-of YYYY-MM-DD [--account U...] [--from-pull RUN_ID | --from-csv PATH] [-v]` — when neither `--from-pull` nor `--from-csv` is given, the CLI auto-resolves to the latest successful Activity Daily pull from `flex_pulls` and prints the chosen `run_id` for transparency.
- `refresh [--as-of YYYY-MM-DD] [--account U...] [--skip-pull] [-v]` — one-shot: `_pull_kinds(["tcf", "activity-daily"], abort_on_failure=True)` → `ledger_snapshot.main` → `ledger_reconcile.main` against the just-pulled `run_id`. Default `--as-of` is today.

## Ledger CLIs (`python -m`)

The four `python -m tradingagents.storage.<name>` entrypoints predate the sub-app and remain supported — they are what the sub-app delegates to. They all call `load_dotenv()` before any imports that touch `default_config`, so `.env` values for the IBKR token and three query IDs are picked up automatically. See [M1-LEDGER.md](M1-LEDGER.md) for storage internals and [`docs/setup/IBKR-SETUP.md`](../setup/IBKR-SETUP.md) for env wiring.

### `ledger_pull` (community 24)

```
python -m tradingagents.storage.ledger_pull --kind {tcf|activity-daily|activity-ytd}
                                            [--query-id N] [--token TOKEN]
                                            [--db PATH] [--dry-run] [--verbose]
```

| Flag | Behaviour |
|------|-----------|
| `--kind` | Required. One of `tcf`, `activity-daily`, `activity-ytd`. Maps via `_KIND_TO_CONFIG_KEY` to a `DEFAULT_CONFIG` key (`ibkr_flex_query_id_tcf`, `_activity_daily`, `_activity_ytd`) and a parser kind (`tcf` or `activity`). |
| `--query-id` | Override the configured numeric Flex query id (rare; useful when testing a new query). |
| `--token` | Override `IBKR_FLEX_TOKEN`. Falls through `args` → `DEFAULT_CONFIG['ibkr_flex_token']` → `os.environ['IBKR_FLEX_TOKEN']`; missing token exits with code 2. |
| `--db` | Override `~/.tradingagents/db/ledger.db` (forwarded to `ledger_store.open_db`). |
| `--dry-run` | Fetch + parse, print summary, skip all DB writes. Exit 0. |
| `--verbose` / `-v` | Switch logging to DEBUG. |

Side effects on success: appends one row to `flex_pulls`, writes the raw XML to `~/.tradingagents/ledger/flex_xml/<run_id>.xml`, and applies `INSERT OR IGNORE` to `ledger_trades`, `ledger_corporate_actions`, `ledger_cash_flows`, `instruments`, `fx_rates_daily`, `positions` (pull-time view). Idempotent: re-running over the same period inserts zero rows because natural keys collide.

### `ledger_backfill_csv` (community 28)

```
python -m tradingagents.storage.ledger_backfill_csv --path PATH
                                                    [--db PATH] [--dry-run] [--verbose]
```

`--path` accepts a single `.csv` file or a directory (recursively globs `**/*.csv`, sorted). For each file, `activity_csv_parser.parse_activity_statement_csv()` produces a `FlexPullResult`; `ledger_store.write_pull_result()` writes it. Per-file `persisted: {...}` and a final `== grand totals` are printed. Idempotent: synthetic `ib_exec_id` values are deterministic over `(account, symbol, datetime, qty, price)`. Used once, on the `IBKR-Sample/` fixture set, to seed pre-Flex-token history.

### `ledger_snapshot` (community 18)

```
python -m tradingagents.storage.ledger_snapshot --account U12126276 --as-of YYYY-MM-DD
                                                [--db PATH] [--verbose]
```

Calls `tradingagents.storage.positions.build_snapshot(conn, account_id, as_of_date)`, which deletes the existing rows for that `(account_id, as_of_date)` key and rebuilds them by replaying `ledger_trades` chronologically with FIFO lot tracking. Prints `wrote N position rows`. Materialized view; safe to re-run.

### `ledger_reconcile` (community 22)

```
python -m tradingagents.storage.ledger_reconcile --account U... --as-of YYYY-MM-DD
                                                 (--from-pull RUN_ID | --from-csv PATH)
                                                 [--db PATH] [--verbose]
```

`--from-pull` and `--from-csv` are mutually exclusive and one is required. `--from-pull` reads `flex_pulls.xml_path` for the given `run_id` and re-parses the cached XML's OpenPositions section (`_positions_from_pull`). `--from-csv` parses the OpenPositions section of an Activity Statement CSV (`_positions_from_csv`). Positions with empty `account_id` are tagged with the `--account` value (safety net for hand-edited fixtures).

`reconcile_positions()` writes one row per (conid, symbol) into `reconciliation_log` tagged `OK`, `INFO`, or `BLOCKER`. The CLI prints `OK=X INFO=Y BLOCKER=Z` and, if any BLOCKER rows exist, lists up to 25 of them and exits with code 1. Otherwise exits 0. Requires `ledger_snapshot` to have been run first for the same `(account, as-of)`.

## Common flags

| Flag | Where | Effect |
|------|-------|--------|
| `--checkpoint` | `tradingagents analyze` | Sets `config["checkpoint_enabled"] = True`; LangGraph saves state after each node so a crashed run can resume. |
| `--clear-checkpoints` | `tradingagents analyze` | Calls `clear_all_checkpoints(DEFAULT_CONFIG["data_cache_dir"])` before starting; prints `Cleared N checkpoint(s).` |
| `--default` | `tradingagents analyze` | Skips every prompt that has a sensible default (today, all four analysts, `default_*` config values for depth/language/provider/thinkers). |
| `--dry-run` | `tradingagents ledger pull`, `python -m ... ledger_pull`, `python -m ... ledger_backfill_csv` | Parse-only; never opens a write transaction. |
| `--verbose` / `-v` | every ledger command (sub-app and `python -m`) | Logging level `DEBUG` instead of `INFO`. |
| `--db` | every `python -m` ledger entrypoint | Override the ledger DB path (forwarded to `ledger_store.open_db`); useful for tests against a tmpfile DB. The sub-app currently uses the default DB path. |
| `--account` / `-a` | every `tradingagents ledger` command | Read commands: optional filter. Write commands: explicit override of the resolution chain (`--account` → `IBKR_ACCOUNT_ID` → DB inference). |
| `--as-of` / `-d` | `ledger snapshot/reconcile/refresh`, `ledger show positions/drift/summary` | Date scope. Required for snapshot/reconcile, defaults to latest/today elsewhere. |
| `--from-pull` / `--from-csv` | `ledger reconcile` | Source for broker positions. Mutually exclusive; auto-resolves to the latest activity-daily pull when both are omitted. |
| `--skip-pull` | `ledger refresh` | Skip step 1 (Flex pull); only re-run snapshot + reconcile. |
| `--json` | `tradingagents ledger show *` | Emit JSON instead of a Rich table. |

## Code map

| File | Role |
|------|------|
| `cli/main.py` | Typer root `app`, `analyze` command, `run_analysis` loop, Rich `Live` layout, `MessageBuffer`. |
| `cli/utils.py` | `questionary` prompts: `get_ticker`, `get_analysis_date`, `select_analysts`, `select_research_depth`, `select_llm_provider`, `select_shallow_thinking_agent`, `select_deep_thinking_agent`, `ask_openai_reasoning_effort`, `ask_anthropic_effort`, `ask_gemini_thinking_config`, `ask_output_language`. |
| `cli/announcements.py` | `fetch_announcements()` (HTTP GET with timeout, silent fallback) and `display_announcements()`. |
| `cli/config.py` | `CLI_CONFIG` dict — announcements URL, timeout, fallback. |
| `cli/models.py` | `AnalystType` enum (`market`/`social`/`news`/`fundamentals`). |
| `cli/stats_handler.py` | `StatsCallbackHandler` — LangChain callback that counts LLM calls, tool calls, tokens, and USD cost via `tradingagents.llm_clients.pricing.compute_cost`. |
| `cli/ledger.py` | `ledger_app` Typer sub-app. Read commands (`show positions/trades/drift/summary`) query `ledger.db` directly; write commands (`pull`, `snapshot`, `reconcile`, `refresh`) delegate to `tradingagents.storage.ledger_*.main(argv)`. Account resolution via `_resolve_account()`; multi-kind pulls via `_pull_kinds()`. |
| `cli/static/welcome.txt` | ASCII banner rendered at the top of `get_user_selections`. |
| `cli/__init__.py` | Suppresses LangChain pending-deprecation warnings on import. |
| `tradingagents/storage/ledger_pull.py` | Live Flex pull CLI. |
| `tradingagents/storage/ledger_backfill_csv.py` | CSV bootstrap CLI. |
| `tradingagents/storage/ledger_snapshot.py` | FIFO snapshot rebuild CLI. |
| `tradingagents/storage/ledger_reconcile.py` | Position-diff CLI. |
| `pyproject.toml` | `[project.scripts]` declares `tradingagents` and `tradingagents-web`. |

## Daily ledger flow

The expected daily sequence is shown below; M8 will eventually schedule it but today it is run by hand. See [`docs/setup/IBKR-SETUP.md`](../setup/IBKR-SETUP.md) for the env vars these commands rely on and [M1-LEDGER.md](M1-LEDGER.md) for what each step writes to the database.

The one-shot form (recommended for interactive use):

```
tradingagents ledger refresh
# pull tcf + activity-daily → snapshot --as-of today → reconcile against the new pull
```

The expanded form (still the only path for cron until M8 lands a scheduler):

```
# 1. Today's executions (if any) + yesterday's positions, cash flows, FX
tradingagents ledger pull            # default kinds: tcf + activity-daily

# 2. Rebuild FIFO snapshot for the as-of date
tradingagents ledger snapshot --as-of YYYY-MM-DD

# 3. Reconcile against broker positions from the activity-daily pull
tradingagents ledger reconcile --as-of YYYY-MM-DD     # auto-resolves --from-pull

# 4. Sanity-check from the same shell
tradingagents ledger show summary
tradingagents ledger show drift              # explains any residual mismatches
```

The `python -m tradingagents.storage.ledger_*` forms remain supported and behave identically — the sub-app delegates to them. Use whichever is more convenient.

A non-zero exit from step 3 (`BLOCKER` rows) is intentionally loud — downstream M2 `build_cycle_context` returns `reconciled=False` when the `reconciliation_log` rows for that date are anything other than all-OK.

## Where to look when something breaks

- **Interactive CLI crashes mid-prompt** — `questionary` returns `None` when the user hits Ctrl-C; every prompt wrapper in `cli/utils.py` checks for that and exits 1 with a red message. If the crash is after prompts (during the LangGraph stream), the traceback is printed below the Live layout once it tears down. The two `try/except` blocks around `record_run_started` / `_log_state` / `record_run_completed` are intentionally `traceback.print_exc()`-only so storage errors never block the user from seeing their report.
- **Interactive CLI saves nothing** — `Save report?` prompt defaults to `Y`; if the user pressed `N` the report is still on disk under `{config['results_dir']}/{ticker}/{date}/reports/*.md` (written incrementally by `save_report_section_decorator`). The `complete_report.md` is only generated by the post-run prompt.
- **`ledger_pull` exits 2** — `IBKR_FLEX_TOKEN` is missing. Check `.env` and `.env.enterprise`; both are loaded by `cli/main.py` and by every ledger CLI's top-level `load_dotenv()`.
- **`ledger_pull --dry-run` shows zero trades** — The Flex query period is wrong. TCF is locked to "Today" by IBKR (Saturdays return empty); Activity Daily covers Last Business Day. Re-check the query in IBKR Account Management.
- **`ledger_pull` shows wrong fields in dry-run** — The XML was fetched but the parser is dropping rows. Run with `-v`; per-row parser failures log + skip rather than abort. The raw XML is at the path printed in the `fetched run_id=... path=...` line.
- **`ledger_snapshot` writes 0 rows** — No `ledger_trades` rows for that account on/before `--as-of`. Confirm with `tradingagents ledger show trades --account U... --since 1900-01-01 --limit 1`.
- **`ledger_reconcile` exits 1** — Look at the printed BLOCKER rows; common causes are missed corporate actions or CSV-bootstrap gaps documented in [M1-LEDGER.md](M1-LEDGER.md). The full diff is in `reconciliation_log` for that date.
- **`tradingagents ledger show positions` says "No positions_snapshot rows found"** — Run `ledger_snapshot` for the account/date first; the inspection CLI never derives, only reads.
