# Analysis Worker & Streaming Callbacks

**Status**: shipped
**Graph community**: 3 (Analysis Storage & Worker), 6 (Activity CSV & Streaming Callbacks)

## Purpose

This subsystem is the runner-and-observer layer between the user-facing entry points (CLI, Web) and the LangGraph agent execution. It separates two concerns:

- **The runner** drives `TradingAgentsGraph.graph.stream()` to completion, captures the final `AgentState`, and persists it to the SQLite index plus filesystem reports.
- **The consumers** are LangChain callbacks that observe the stream as it runs: a CLI Rich live layout, a web SSE event queue, and a stats tracker that counts LLM calls / tools / tokens / USD cost.

The runner exists in two flavours that share the same callbacks: `run_analysis()` in `cli/main.py` (synchronous, foreground, Rich Live) and `run_analysis_worker()` in `web/backend/analysis_worker.py` (background thread, SSE queue). Both end the same way: write a `full_states_log_*.json`, upsert a row into `analyses.db`, and (optionally) save markdown reports.

## Architecture

```
[CLI run]  ---------+                                      +-> MessageBuffer (CLI live display)
                    v                                      |
               TradingAgentsGraph.stream()  --callbacks--> +-> StatsCallbackHandler (token/cost)
                    ^                                      |
                    |                                      +-> WebSSECallback (queue -> SSE)
[Web run]  --AnalysisWorker thread--+                      |
                                                           v
                                                    analysis_store.py -> analyses.db
                                                           v
                                                    reports/<TICKER>_<TS>/*.md
```

Both entry points construct a `TradingAgentsGraph` with `callbacks=[...]`, then drive `graph.graph.stream(init_state, **args)` chunk-by-chunk. The callbacks fire from inside LangChain's runnable machinery; the chunk loop is responsible for *post-hoc* state-transition logic that callbacks can't see (e.g. "Bull Researcher just finished, mark Bear in_progress").

## Run lifecycle

The two runners follow the same five-phase shape, driven by what shows up in successive stream chunks:

1. **Pre-flight.** Build a config dict from `DEFAULT_CONFIG` plus user/request overrides (`llm_provider`, `deep_think_llm`, `quick_think_llm`, `max_debate_rounds`, `max_risk_discuss_rounds`, `output_language`, `checkpoint_enabled`). Compute `run_id = make_run_id(ticker, trade_date, started_at)`. Insert a `status='running'` row via `record_run_started()` so the listing UI shows the run while it's live.

2. **Analyst pool.** As chunks arrive carrying `market_report` / `sentiment_report` / `news_report` / `fundamentals_report`, the runner calls `buffer.update_report_section(...)`. Status transitions follow `ANALYST_ORDER = ["market", "social", "news", "fundamentals"]`: each analyst is `pending` -> `in_progress` -> `completed` based on whether its report key is populated in the accumulated `report_sections`.

3. **Researcher debate.** When `chunk["investment_debate_state"]` appears, Bull/Bear/Manager are flipped to `in_progress`. `bull_history`, `bear_history`, and `judge_decision` from the debate state are pushed into `investment_plan` as `### Bull Researcher Analysis` / `### Bear Researcher Analysis` / `### Research Manager Decision` sections. Once `judge_decision` is non-empty the trio flips to `completed` and `Trader` flips to `in_progress`.

4. **Trader.** A `chunk["trader_investment_plan"]` writes the trader plan and flips `Trader` -> `completed`, `Aggressive Analyst` -> `in_progress`.

5. **Risk panel + Portfolio Manager.** `chunk["risk_debate_state"]` carries `aggressive_history`, `conservative_history`, `neutral_history`, and `judge_decision`. Each non-empty history section is appended to `final_trade_decision` with a header. When `judge_decision` arrives the four roles (Aggressive, Conservative, Neutral, Portfolio Manager) all flip to `completed`.

6. **Persist.** After the stream loop:
   - `graph._log_state(trade_date, final_state, ticker=..., meta=...)` writes `full_states_log_{trade_date}.json`.
   - `record_run_completed()` updates the `analyses` row with `rating_raw`, `decision_bucket`, `price_target`, `horizon_days_min/max`, `llm_calls`, `tool_calls`, `tokens_in/out`, `cost_usd`, `state_log_path`, `reports_dir`.
   - On error: `record_run_failed(status='error')`. On user cancel (web only): `record_run_failed(status='cancelled')`.

## Callbacks

All three callbacks are subclasses of `langchain_core.callbacks.BaseCallbackHandler`, attached at graph construction (`TradingAgentsGraph(callbacks=[...])`) and at stream time (`propagator.get_graph_args(callbacks=[...])`). They observe the same events from different angles.

### `StatsCallbackHandler` — `cli/stats_handler.py`

Tracks LLM call counts, tool counts, token usage, and USD cost across a run. Used by both CLI and web (the worker constructs one per job).

- `on_llm_start` / `on_chat_model_start` — increments `llm_calls`. Captures the model identifier from `serialized["kwargs"]["model_id" | "model" | "model_name"]` keyed by `run_id` for end-of-call pricing.
- `on_llm_end` — reads `usage_metadata` off the AIMessage on the last generation, increments `tokens_in` / `tokens_out`, and calls `compute_cost(provider, model_id, tokens_in, tokens_out)` to add to `cost_usd`. Returns silently when the provider doesn't surface usage (older Bedrock models, mocked tests).
- `on_tool_start` — increments `tool_calls`.
- `get_stats()` — thread-safe snapshot returning `{llm_calls, tool_calls, tokens_in, tokens_out, cost_usd}`.

The CLI footer reads from `get_stats()` every refresh; the web worker reads it once at end-of-run to embed in the state log `meta` block and the `analyses` row.

### `WebSSECallback` — `web/backend/sse_handler.py`

Translates the same callback hooks into JSON event dicts, then drops them onto `job._event_queue` (an `asyncio.Queue`) via `loop.call_soon_threadsafe()` because the worker runs in a thread but the queue is consumed by the async SSE handler.

Event types emitted:

- `agent_status` — `{agent, team, status}` whenever a status flips.
- `report_update` — `{section, title, content, is_final}` whenever a `report_sections` entry changes.
- `message` — `{timestamp, msg_type, content}` for stream messages (truncated to 300 chars on the wire).
- `tool_call` — `{timestamp, tool_name, args}` (args truncated to 200 chars).
- `debate_update` — `{team, round, total_rounds, bull|bear|manager | aggressive|conservative|neutral|judge, latest_speaker, is_final}`.
- `stats_update` — incremental deltas: `llm_calls_delta`, `tool_calls_delta`, `tokens_in_delta`, `tokens_out_delta`, `cost_delta`, `elapsed_seconds`.
- `analysis_complete` — `{decision}`. Final domain event.
- `error` — `{message}`.
- `stream_end` — empty payload, terminates the SSE generator's `while` loop in `router_analysis.py`.

`translate_chunk_to_events()` ports the CLI's chunk-handling state machine to event dicts. It uses a caller-owned `debate_tracker` dict to length-diff `bull_history` / `bear_history` / `judge_decision` (and the risk equivalents) across chunks so the frontend can render which speaker is currently active.

### `MessageBuffer` (CLI) — `cli/main.py`

Not a callback — a stateful struct that the CLI loop pokes at directly while consuming the stream. Drives the Rich Live layout from `create_layout()` (header / progress / messages / analysis / footer split).

- `init_for_analysis(selected_analysts)` builds `agent_status` (one entry per active agent) and `report_sections` (filtered by the analyst-key whitelist in `REPORT_SECTIONS`).
- `add_message(type, content)` and `add_tool_call(name, args)` push into bounded `deque`s for the messages panel.
- `update_agent_status(agent, status)` and `update_report_section(section, content)` are the mutators the chunk loop calls.
- `classify_message_type()` (free function) routes a LangChain `AIMessage`/`HumanMessage`/`ToolMessage` to one of `("Agent", "User", "Control", "Data", "System")`. `extract_content_string()` flattens dict/list content shapes into a display string.
- `format_tokens(n)` and `format_tool_args(args, max_length=80)` are display helpers used by the footer and messages panel.

The CLI's `run_analysis()` wraps `add_message`, `add_tool_call`, and `update_report_section` with `save_message_decorator` / `save_tool_call_decorator` / `save_report_section_decorator` so every mutation also writes to `message_tool.log` and to per-section markdown files under `<results_dir>/<ticker>/<trade_date>/reports/`.

## Persistence

A single run can write to several locations:

1. **`~/.tradingagents/db/analyses.db`** (override: `TRADINGAGENTS_DB_PATH`). SQLite index over runs. Schema in `tradingagents/storage/analysis_store.py` — `analyses` table keyed on the human-readable `run_id = {TICKER}_{YYYY-MM-DD}_{epoch}`, with a `LEFT JOIN`-able `outcomes` table populated later by `evaluate.py`. Read API: `list_runs()`, `get_run()`, `get_run_by_key(ticker, trade_date)`. Write API: `record_run_started()` -> `record_run_completed()` (or `record_run_failed()`); `upsert_full_run()` is the single-shot variant used by the backfill path. WAL mode, autocommit, schema versioned via `PRAGMA user_version` (currently `2`, idempotent migrations from older shapes).

2. **`<results_dir>/<TICKER>/TradingAgentsStrategy_logs/full_states_log_<DATE>.json`** (default `~/.tradingagents/logs/`, override: `TRADINGAGENTS_RESULTS_DIR`). Canonical JSON dump of the final `AgentState` written by `TradingAgentsGraph._log_state()`. Top-level keys: `company_of_interest`, `trade_date`, the four `*_report` strings, the full `investment_debate_state` and `risk_debate_state` sub-objects, `trader_investment_decision`, `investment_plan`, `final_trade_decision`, and an optional `meta` block carrying `run_id`, `run_started_at`, `run_completed_at`, `duration_seconds`, `llm_provider`, `deep_think_llm`, `quick_think_llm`, `analysts`, `research_depth`, `output_language`, `decision`, `job_id` (web only), `source` (`"cli"` | `"web"` | `"backfill"`), and the stats snapshot.

3. **`<results_dir>/<TICKER>/<DATE>/reports/<section>.md`**. Per-section markdown written by the CLI's `save_report_section_decorator`. One file per `report_sections` key (`market_report.md`, `sentiment_report.md`, `news_report.md`, `fundamentals_report.md`, `investment_plan.md`, `trader_investment_plan.md`, `final_trade_decision.md`). The web worker does not write these — its agent output flows through SSE instead.

4. **`./reports/<TICKER>_<YYYYMMDD>_<HHMMSS>/`** (project-relative, opt-in). Pretty CLI report dir produced by `save_report_to_disk()` when the user answers `Y` to "Save report?" at the end of `run_analysis()`. Subfolders `1_analysts/`, `2_research/`, `3_trading/`, `4_risk/`, `5_portfolio/` plus a consolidated `complete_report.md`. The path is back-pinned onto the `analyses` row via `pretty_report_dir` after the user confirms.

5. **`~/.tradingagents/cache/checkpoints/<TICKER>.db`** (override: `TRADINGAGENTS_CACHE_DIR`). Per-ticker LangGraph SqliteSaver checkpoints. Only written when `config["checkpoint_enabled"]` is true (CLI `--checkpoint`, web `request.checkpoint_enabled`). Thread ID is `sha256("{TICKER}:{date}")[:16]`. See `tradingagents/graph/checkpointer.py` (`get_checkpointer`, `has_checkpoint`, `checkpoint_step`, `clear_checkpoint`, `clear_all_checkpoints`). On successful `propagate()` the checkpoint is cleared to avoid stale state.

6. **`~/.tradingagents/memory/trading_memory.md`** (override: `TRADINGAGENTS_MEMORY_LOG_PATH`). Decision log appended via `MemoryLog.store_decision(ticker, trade_date, final_trade_decision)` after every successful `propagate()`. Always on. Optional rotation via `memory_log_max_entries` config (None = unlimited; older resolved entries pruned when set; pending entries never pruned).

`display_complete_report(final_state)` is the post-run terminal renderer — pure Rich panels, no persistence side-effects.

## Code map

| Layer | File | Role |
|-------|------|------|
| Web runner | `web/backend/analysis_worker.py` | `run_analysis_worker(job)` thread function. Constructs `WebSSECallback` + `StatsCallbackHandler`, drives `graph.graph.stream()`, persists to `analyses.db` + state log, signals job-manager terminal state. |
| Web SSE | `web/backend/sse_handler.py` | `WebSSECallback` (LangChain -> SSE event JSON via `asyncio.Queue`), `translate_chunk_to_events()` (chunk -> list of event dicts), `TEAM_MAP`, `SECTION_TITLES`. |
| Web job state | `web/backend/job_manager.py` | `Job` dataclass (`_event_queue`, `_loop`, `cancelled`, `run_id`), `JobManager` registry, `complete_job` / `fail_job` / `cancel_job`. |
| Web HTTP | `web/backend/router_analysis.py` | `POST /analysis` (submit), `POST /analysis/{job_id}/cancel`, `GET /analysis/{job_id}/stream` (SSE response, breaks on `stream_end`). |
| CLI runner | `cli/main.py` | `analyze()` Typer command, `run_analysis()`, `MessageBuffer`, `create_layout()`, `update_display()`, `display_complete_report()`, `save_report_to_disk()`, helpers `format_tokens` / `format_tool_args` / `classify_message_type` / `extract_content_string`. |
| Stats callback | `cli/stats_handler.py` | `StatsCallbackHandler`, `_model_from_serialized()`. Used by both CLI and web. |
| State log | `tradingagents/graph/trading_graph.py` | `TradingAgentsGraph._log_state()` writes `full_states_log_{date}.json`. Accepts optional `ticker` / `meta` for callers (the web worker) that bypass `propagate()`. |
| Run index | `tradingagents/storage/analysis_store.py` | Schema (`analyses`, `outcomes`, `portfolios`, `portfolio_holdings`, `portfolio_runs`), `make_run_id()`, `open_db()` context manager, write API (`record_run_started`, `record_run_completed`, `record_run_failed`, `upsert_full_run`, `attach_outcome`), read API (`list_runs`, `get_run`, `get_run_by_key`, `runs_needing_outcomes`). |
| Outcome eval | `tradingagents/storage/evaluate.py` | `python -m tradingagents.storage.evaluate` — reads ripe `analyses` rows, fetches entry/exit closes via yfinance, attaches `outcomes` rows with alpha vs SPY and sector ETF, `was_correct` per `decision_bucket`. |
| DB backfill | `tradingagents/storage/backfill.py` | `python -m tradingagents.storage.backfill` — walks `<results_dir>/<TICKER>/TradingAgentsStrategy_logs/full_states_log_*.json` and upserts `analyses` rows. Idempotent on the natural key `(ticker, trade_date, started_at)`. |
| Checkpointer | `tradingagents/graph/checkpointer.py` | `get_checkpointer`, `has_checkpoint`, `checkpoint_step`, `clear_checkpoint`, `clear_all_checkpoints`. Per-ticker SQLite. |
| Agent state | `tradingagents/agents/utils/agent_states.py` | `AgentState` (TypedDict), `InvestDebateState`, `RiskDebateState` — the contract every callback and persistence layer reads. |

## State-log backfill

Old runs (pre-state-log era) only have per-section markdown on disk. `scripts/backfill_state_logs.py` reconstructs `full_states_log_<date>.json` files for them as a one-shot, so the DB-backfill pass that follows can index them.

- `_backfill_one(ticker_dir, *, force, dry_run)` — walks `<results_dir>/<TICKER>/<DATE>/reports/*.md` for one ticker, skips date directories that already have a state log (unless `--force`), skips date directories with no `*.md` files at all (dead runs).
- `_build_payload(ticker, trade_date, section_dir, pretty_dir)` — reads the seven per-section markdown files from `<DATE>/reports/`, optionally enriches `investment_debate_state` and `risk_debate_state` from the pretty CLI report directory's `2_research/{bull,bear,manager}.md` and `4_risk/{aggressive,conservative,neutral}.md`, extracts the rating from the final-decision text, returns the payload dict matching the live state-log schema with `meta.source = "backfill"`.
- `_extract_rating(text)` — regex `**Rating**: <Word>` -> one of `Buy | Sell | Hold | Overweight | Underweight`.
- `_find_pretty_dir(ticker, trade_date)` — most-recent `reports/<TICKER>_<YYYYMMDD>_*` directory by mtime, used to recover sub-team breakdowns the per-section markdown collapses.

Run order for a fresh box that inherits historical runs: `scripts/backfill_state_logs.py` first to fabricate state logs, then `python -m tradingagents.storage.backfill` to upsert `analyses` rows, then `python -m tradingagents.storage.evaluate` to attach outcomes.

## Where to look when something breaks

- **Run hangs (no progress, no SSE).** Check whether the LangGraph stream is producing chunks at all — `cli/main.py` and `web/backend/analysis_worker.py` both `for chunk in graph.graph.stream(...)`. Hang upstream of the loop = a single LLM call timing out (look at `StatsCallbackHandler.llm_calls` in the footer / SSE; it should be ticking up). Hang inside means the graph node isn't yielding — usually a tool with no timeout.
- **SSE drops mid-run.** `router_analysis.py` keepalive is 15s; longer LLM calls will emit `: ping` comments. The generator only breaks on `stream_end` or exception. If the browser disconnects, the worker keeps running — `job._event_queue` fills up and the run still completes and persists; reload `GET /analysis/{job_id}/stream` to pick up remaining buffered events.
- **Report missing from listing.** Check `analyses.status` for the `run_id` — `'running'` means the worker died before `record_run_completed`; `'error'` / `'cancelled'` means it failed. State log exists but row missing -> run `python -m tradingagents.storage.backfill --tickers <TICKER>`. Row exists but `state_log_path` is null -> `_log_state` raised mid-finalize; check the worker's stderr for the traceback.
- **Checkpoint resume fails.** Per-ticker DB at `<data_cache_dir>/checkpoints/<TICKER>.db` — `clear_checkpoint(data_cache_dir, ticker, date)` removes only that thread's rows; `clear_all_checkpoints(data_cache_dir)` (also exposed via CLI `--clear-checkpoints`) wipes the directory. If schema mismatches after a LangGraph upgrade the file will need manual deletion.
- **Tokens not counted (footer shows `Tokens: --`).** Provider didn't surface `usage_metadata` on the AIMessage. `StatsCallbackHandler.on_llm_end` returns silently in that case. Fix lives in the LLM client, not here — confirm with `_model_from_serialized` that `serialized["kwargs"]` carries a model id; if not, the provider wrapper isn't passing it through.
- **Cost is zero but tokens are counted.** `compute_cost(provider, model_id, ...)` returned 0 — the model id isn't in `tradingagents/llm_clients/pricing.py`. Add it or accept the gap.
- **Web run shows in listing as `running` forever.** `record_run_failed` was never called. The worker's outer `try` block is guarded; an uncaught exception in `finally` (e.g. event queue gone) is the only way to skip it. Check the worker's stderr.
