# Web — FastAPI Backend + React Frontend

**Status**: in tree, optional. CLI (`tradingagents`) is the primary interface.
**Graph community**: 11 (FastAPI Backend Routes), 12 (Reports & Evaluation Routes), 21 (Dashboard Page Hooks)

## Purpose

Secondary UI for kicking off and monitoring an analysis run from a browser, and for browsing past runs that the CLI or backfill has already persisted. Everything the web layer does is a thin wrapper over what the CLI already drives — same `TradingAgentsGraph`, same `analyses.db`, same `MessageBuffer` state machine. No data path is web-exclusive.

The CLI stays primary because:

- The graph stream is the source of truth and runs identically under both entry points; the web layer adds a translation step (chunk → SSE event) and a job lifecycle on top.
- A run survives the web UI being closed only if `analyses.db` already has the index row — the same row the CLI writes. The reports listing is therefore meaningful even with no web traffic.
- M3+ data-plane work (cycle context, planner, executor) is wired through the CLI/orchestrator; the web UI only sees its outputs through the report viewer.

## Architecture

```
[SetupForm] -> POST /api/analysis -> JobManager -> AnalysisWorker (thread) -> TradingAgentsGraph
                                                              |
                                                              v
                                                      WebSSECallback -> asyncio.Queue
                                                              |
[DashboardPage] <- SSE GET /api/analysis/{id}/stream <--------+
                                                              v
[ReportViewer] <- GET /api/reports/by-key/{t}/{d} <- analyses.db <- record_run_completed
```

Three process-local pieces collaborate:

1. `JobManager` (in-memory dict) — owns `Job` objects keyed by UUID. Each `Job` carries the request, status, and an `asyncio.Queue` the SSE generator drains.
2. `analysis_worker.run_analysis_worker` — runs on a `ThreadPoolExecutor` (3 workers, defined in `web/backend/main.py`). Drives `graph.graph.stream(...)` and translates each chunk into SSE events.
3. `WebSSECallback` — a LangChain `BaseCallbackHandler` registered on the graph. It pushes per-LLM-call and per-tool-call stats events onto the same queue the worker writes to.

The frontend is a Vite + React + Tailwind app served separately on port 5173 in dev. It talks to the backend over CORS-allowed `http://localhost:8000` (allow-list pinned in `main.py`).

## API surface

All routes are mounted under `/api` from `web/backend/main.py`.

| Method | Path | Purpose | Returns |
|--------|------|---------|---------|
| POST | `/api/analysis` | Kick off a new run. Creates a `Job`, submits the worker to the thread pool. | `AnalysisResponse { job_id, status }` |
| POST | `/api/analysis/{job_id}/cancel` | Set `job.cancelled = True`. The worker checks this between graph chunks. | `{ job_id, status: "cancelling" }` |
| GET | `/api/analysis/{job_id}/stream` | Server-Sent Events stream of the run. Drains `job._event_queue` until a `stream_end` event. Emits `: ping` keepalive every 15 s. | `text/event-stream` |
| GET | `/api/jobs` | List every in-memory job (this process only). | `list[JobStatus]` |
| GET | `/api/jobs/{job_id}` | Single in-memory job. | `JobStatus` |
| GET | `/api/reports` | Paginated list of past runs from `analyses.db`. Filters: `ticker`, `decision`, `from_date`, `to_date`, `limit`, `offset`. | `{ reports: [summary…] }` |
| GET | `/api/reports/by-key/{ticker}/{trade_date}` | Most recent run for `(ticker, trade_date)`. Used by the existing `/report/:t/:d` frontend route. | `{ run_id, ticker, trade_date, summary, state }` |
| GET | `/api/reports/{run_id}` | Full state log + summary by `run_id`. | `{ run_id, ticker, trade_date, summary, state }` |
| GET | `/api/config/models` | Per-provider quick/deep model catalog from `tradingagents.llm_clients.model_catalog.MODEL_OPTIONS`. | `{ providers: { provider: { quick, deep } } }` |

There is no evaluation router. Evaluation columns (`return_pct`, `alpha_vs_market`, `alpha_vs_sector`, `was_correct`) are written into `analyses.db` by `tradingagents/storage/evaluate.py` out-of-band and surface through the existing `/api/reports*` payloads.

## Job lifecycle

`Job` lives entirely in `JobManager._jobs` (a process-local dict in `web/backend/job_manager.py`). It is not persisted; the durable record is the row written into `analyses.db` by `record_run_started` / `record_run_completed` / `record_run_failed`.

States and transitions:

| State | Set by | Notes |
|-------|--------|-------|
| `queued` | `JobManager.create_job` | Returned synchronously by `POST /api/analysis`. |
| `running` | `analysis_worker` (start) | Also calls `record_run_started` so the listing UI shows the in-flight run. |
| `completed` | `JobManager.complete_job` | Worker has finished `graph.graph.stream(...)`, written `final_states_log_*.json` via `graph._log_state`, and called `record_run_completed`. |
| `error` | `JobManager.fail_job` | Worker raised. Writes `record_run_failed(status="error")`. |
| `cancelled` (in DB) | Worker observed `job.cancelled` mid-stream | Job is marked failed in memory with error `"cancelled"`; DB row is closed with `status="cancelled"`. |

`Job.run_id` is the storage layer's run id (`make_run_id(ticker, trade_date, started_at)`) and is the link between in-memory job state and the durable row in `analyses.db`.

## SSE event protocol

The wire format is plain SSE: each event is JSON serialized into a `data: …` line, followed by a blank line. Generated by `web/backend/router_analysis.py:event_generator`. Comment-style `: ping` lines are sent every 15 s of queue silence to keep proxies from closing the connection.

Event envelope: `{ "type": str, "payload": dict }`.

| `type` | Emitted from | Payload shape |
|--------|--------------|---------------|
| `agent_status` | `translate_chunk_to_events` + worker boot | `{ agent, team, status }` where `status ∈ {pending, in_progress, completed, error}`. `team` from `TEAM_MAP` in `sse_handler.py`. |
| `message` | `translate_chunk_to_events` | `{ timestamp, msg_type, content }`. `msg_type` from `_classify_message`: `User`, `Agent`, `Data`, `Control`, `System` (truncated to 300 chars). |
| `tool_call` | `WebSSECallback.on_tool_start` | `{ timestamp, tool_name, args }` (args truncated to 200 chars). |
| `report_update` | `translate_chunk_to_events` per analyst report and per debate turn | `{ section, title, content, is_final }`. `section ∈ {market_report, sentiment_report, news_report, fundamentals_report, investment_plan, trader_investment_plan, final_trade_decision}`. `title` from `SECTION_TITLES`. `is_final = True` when the section will not change again. |
| `debate_update` | `translate_chunk_to_events` | Research: `{ team: "research", round, total_rounds, bull, bear, manager, latest_speaker, is_final }`. Risk: `{ team: "risk", round, total_rounds, aggressive, conservative, neutral, judge, latest_speaker, is_final }`. `latest_speaker` is computed by length-diffing the prior chunk's history strings (see `debate_tracker` in the worker). |
| `stats_update` | `WebSSECallback` (per-LLM, per-tool) + worker (per-chunk) | Either delta payload `{ llm_calls_delta, tool_calls_delta, tokens_in_delta, tokens_out_delta, cost_delta }` or absolute `{ elapsed_seconds }`. `cost_delta` is computed via `tradingagents.llm_clients.pricing.compute_cost(provider, model_id, in, out)`. |
| `analysis_complete` | Worker (success path) | `{ decision }` — the post-`process_signal` rating string. |
| `error` | Worker (exception path) | `{ message }`. |
| `stream_end` | Worker `finally:` | Empty payload. The HTTP generator closes after this. |

`_classify_message` (in `sse_handler.py`) maps a LangChain message to its `msg_type`: `HumanMessage` with content `"Continue"` → `Control`, other `HumanMessage` → `User`, `ToolMessage` → `Data`, `AIMessage` → `Agent`, anything else → `System`.

## Frontend state

Two hooks own all dashboard state. They are pure: every state transition is driven by an SSE event.

- `useSSE(jobId, onEvent)` — opens an `EventSource` to `/api/analysis/{jobId}/stream`, JSON-parses each `data:` line, and calls `onEvent(event)`. Closes on `stream_end` or any error. Tracks `connected` and `error` for the UI banner.
- `useAnalysisState(analysts, ticker, analysisDate, jobId)` — returns `[state, dispatch]`. `dispatch` is the `onEvent` handler passed to `useSSE`. Each `SSEEventType` has a `case` in the reducer and produces a new `AnalysisState`:
  - `agent_status` → updates the matching `AgentInfo.status` inside `agentTeams` and recounts `stats.agents_completed`.
  - `message` / `tool_call` → prepends a `MessageEntry` (capped at 50).
  - `report_update` → upserts a `ReportSection` into the `reportSections: Map<ReportSectionKey, ReportSection>` and sets `activeReportSection` to the just-updated key.
  - `debate_update` → replaces `researchDebate` or `riskDebate` wholesale.
  - `stats_update` → adds deltas into `state.stats`; the `elapsed_seconds` field is absolute.
  - `analysis_complete` → flips `status` to `completed`, stores `decision`.
  - `error` → flips `status` to `error`, stores `errorMessage`.
  - `stream_end` → sets `streamDone = true`.

`DashboardPage` is the only consumer of those two hooks. It also owns `pinnedSection`: while the run is live the active report tab follows `state.activeReportSection`; once `streamDone` flips, the UI auto-pins `final_trade_decision` if present.

`ReportViewerPage` does not use SSE. On mount it issues `GET /api/reports/by-key/{ticker}/{tradeDate}`, merges `summary` (from `analyses.db`) into `state.meta`, and renders the persisted `state_log_path` JSON. Any debate is reconstructed from `investment_debate_state` / `risk_debate_state` in the saved state via `buildResearchDebate` / `buildRiskDebate`.

`SetupPage` calls `POST /api/analysis`, then `navigate(\`/dashboard/${job_id}\`, { state: {...} })`. The dashboard reads `ticker`, `analysisDate`, and `analysts` off `location.state`, so a hard refresh of the dashboard URL loses analyst selection (falls back to all four).

## Code map

| Layer | File | Role |
|-------|------|------|
| App factory | `web/backend/main.py` | Mounts the four routers under `/api`, configures CORS for `localhost:5173`, owns the `ThreadPoolExecutor(max_workers=3)`. `start()` is the `tradingagents-web` entry point. |
| Models | `web/backend/models.py` | `AnalysisRequest`, `AnalysisResponse`, `JobStatus` Pydantic models. |
| Job state | `web/backend/job_manager.py` | `Job` dataclass (incl. `_event_queue`, `_loop`, `cancelled`) and `JobManager` (in-memory dict, no persistence). Module-level singleton `job_manager`. |
| Worker | `web/backend/analysis_worker.py` | `run_analysis_worker(job)` — runs on the executor. Builds `TradingAgentsGraph` from `DEFAULT_CONFIG` + request overrides, registers `WebSSECallback` and `StatsCallbackHandler`, drains `graph.graph.stream(...)` into events, persists final state log + `analyses.db` row. |
| SSE callback | `web/backend/sse_handler.py` | `WebSSECallback` (LangChain callback → SSE) and `translate_chunk_to_events` (port of the CLI display state machine, lines 1056–1153 of `cli/main.py`). Defines `TEAM_MAP`, `SECTION_TITLES`, `_classify_message`, `_research_round`, `_risk_round`. |
| Routes: analysis | `web/backend/router_analysis.py` | `POST /analysis`, `POST /analysis/{id}/cancel`, `GET /analysis/{id}/stream` (the SSE endpoint with 15 s keepalive). |
| Routes: jobs | `web/backend/router_jobs.py` | `GET /jobs`, `GET /jobs/{id}` — process-local only. |
| Routes: reports | `web/backend/router_reports.py` | `GET /reports`, `GET /reports/{run_id}`, `GET /reports/by-key/{ticker}/{trade_date}`. Reads `analyses.db` via `analysis_store.list_runs` / `get_run` / `get_run_by_key`. |
| Routes: config | `web/backend/router_config.py` | `GET /config/models` — exposes `MODEL_OPTIONS` to the setup form. |
| Storage (read) | `tradingagents/storage/analysis_store.py` | `make_run_id`, `open_db`, `record_run_started`, `record_run_completed`, `record_run_failed`, `list_runs`, `get_run`, `get_run_by_key`. |
| Storage (eval) | `tradingagents/storage/evaluate.py` | Writes `return_pct`, `alpha_vs_market`, `alpha_vs_sector`, `was_correct` columns into existing rows. Surfaces through `/api/reports*` without a dedicated route. |
| Frontend entry | `web/frontend/src/main.tsx`, `App.tsx` | React 18 + `react-router-dom` v6; three routes: `/`, `/dashboard/:jobId`, `/report/:ticker/:tradeDate`. |
| Frontend types | `web/frontend/src/types.ts` | `SSEEvent`, `AnalysisState`, `ReportSectionKey`, `TEAM_ORDER`, `SECTION_TITLES`. |
| Frontend hooks | `web/frontend/src/hooks/useSSE.ts`, `useAnalysisState.ts` | SSE subscription + state reducer (community 21). |
| Frontend pages | `web/frontend/src/pages/{Setup,Dashboard,ReportViewer}Page.tsx` | Page shells; SetupPage POSTs, DashboardPage subscribes, ReportViewerPage GETs by-key. |
| Frontend components | `web/frontend/src/components/setup/{SetupForm,RecentReports}.tsx`, `messages/MessageFeed.tsx`, `progress/AgentProgress.tsx`, `report/{AnalysisPanel,DebateView,ReportSection}.tsx`, `layout/{DashboardLayout,Footer}.tsx`, `common/{StatusBadge,MarkdownRenderer}.tsx` | Presentation only. State is owned by the page-level hooks. |
| Frontend build | `web/frontend/{vite,tailwind,postcss}.config.*` | Vite dev server on port 5173, Tailwind 3 with `@tailwindcss/typography`. |

## Running the web UI

Backend (Python):

```bash
tradingagents-web                    # entry: web.backend.main:start (pyproject.toml [project.scripts])
# binds 127.0.0.1:8000, reload watches web/backend, tradingagents, cli (*.py only)
# disable reload with: TRADINGAGENTS_WEB_RELOAD=0 tradingagents-web
```

Frontend (Vite dev server):

```bash
cd web/frontend
npm install
npm run dev                          # serves on http://localhost:5173
npm run build                        # tsc && vite build → dist/
```

Open `http://localhost:5173` in a browser. The setup form requires the backend to be reachable (it fetches `/api/config/models` on mount).

CORS is locked to `http://localhost:5173`. If you serve the frontend from anywhere else (different port, different host) you must edit `allow_origins` in `web/backend/main.py`; there is no env var for it.

## Where to look when something breaks

- **SSE drops mid-run / `Connection lost` banner** — first suspect is the uvicorn reloader picking up a `.pyc` write. The reloader is scoped to `web/backend`, `tradingagents`, `cli` and excludes `__pycache__/*`, but lazy imports during a run can still trip it. Set `TRADINGAGENTS_WEB_RELOAD=0` to confirm. The `: ping` keepalive is on a 15 s timer; if you see the stream die exactly on that boundary, it's an upstream proxy, not the app.
- **Job stuck in `running` forever** — the worker thread crashed before reaching the `finally:` block. Check the uvicorn console for the `traceback.print_exc()` output; the in-memory `Job.status` won't update but the DB row will be left with `status='running'`. Restarting the backend clears the in-memory dict; the orphaned DB row stays until manually fixed.
- **Cancel doesn't stop the run** — `cancel_job` only flips `Job.cancelled`. The worker checks it between graph chunks (`for chunk in graph.graph.stream(...)`). If the current chunk is mid-LLM-call, cancel won't take effect until the call returns. There is no thread interrupt.
- **`/api/reports/by-key/...` returns 404** — the `(ticker, trade_date)` pair has no row in `analyses.db`. Either the run never reached `record_run_started` (worker died very early) or you're querying with a different ticker case. `analysis_store.list_runs` upper-cases `ticker` on insert and on filter; the by-key route does not, so casing must match what was persisted.
- **Report viewer renders empty sections** — `state_log_path` from the DB row is missing or unreadable. `_safe_load_state_log` returns `None` silently; the viewer then falls back to the DB summary fields only. Confirm `~/.tradingagents/results/<TICKER>/TradingAgentsStrategy_logs/full_states_log_<DATE>.json` exists and is valid JSON.
- **Frontend can't reach backend / setup form shows "Cannot reach backend"** — the form fetches `/api/config/models` on mount. Backend not running, wrong port, or browser pinned to a different origin (CORS). Check `curl http://localhost:8000/api/config/models`. The fetch URL is hardcoded as `API_BASE = 'http://localhost:8000'` across the page-level files; there is no `VITE_API_BASE` env var.
- **Stats counters look wrong** — `WebSSECallback.on_chat_model_start` increments `llm_calls_delta` for chat models; `on_llm_start` records the model id but does not increment (non-chat completions are rare in this codebase). `cost_delta` requires `usage_metadata` on the AIMessage; providers that don't return it will undercount cost.
- **Debate panel shows the wrong "latest speaker"** — both `translate_chunk_to_events` branches diff history-string lengths against the `debate_tracker` dict carried across chunks. If the worker is restarted mid-stream (not normally possible) the diff baseline resets and the indicator can flip incorrectly for one event.
