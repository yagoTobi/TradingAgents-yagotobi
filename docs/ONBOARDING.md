# Onboarding — Day 1

Goal: clone → environment → first agent run → first IBKR Flex pull. Should take ~30 minutes.

If anything breaks, jump to [Where to look when something breaks](#where-to-look-when-something-breaks) at the bottom.

## What you are getting into

TradingAgents is evolving from a single-asset research pipeline into a fully-managed personal portfolio system. Read these in order:

1. [`README.md`](../README.md) — 60-second overview of the upstream project.
2. [`docs/ARCHITECTURE.md`](ARCHITECTURE.md) — three-plane architecture (data / agent / operations).
3. [`docs/ROADMAP.md`](ROADMAP.md) — six milestones (M1 shipped, M2 active).
4. [`docs/subsystems/M1-LEDGER.md`](subsystems/M1-LEDGER.md) — broker-truth ingestion, the only thing currently live.

For deeper subsystem dives, see [`docs/subsystems/`](subsystems/).

## Prerequisites

- Python 3.13 (3.10+ works; pinned at 3.13 in CI).
- `uv` (preferred) or `pip` + venv.
- An LLM provider API key (any of: OpenAI, Anthropic, Google, AWS Bedrock, Azure, DeepSeek, Qwen, GLM, OpenRouter, Ollama).
- (Optional, for M1) IBKR account with Flex Web Service enabled.

## 1. Clone & install

```bash
git clone <your-fork>
cd TradingAgents-yagotobi

# uv (preferred)
uv sync

# or pip
python -m venv .venv && source .venv/bin/activate
pip install -e .
```

## 2. Configure secrets

```bash
cp .env.example .env
```

Edit `.env`. Minimum required for a first run: **one** LLM provider key + **one** market-data key.

```dotenv
# LLM (pick one)
ANTHROPIC_API_KEY=sk-ant-...
# or OPENAI_API_KEY=...
# or AWS Bedrock — see docs/setup/IBKR-SETUP.md companion (TBD: LLM-SETUP.md)

# Market data (free tiers work)
ALPHA_VANTAGE_API_KEY=...    # 25 req/day free
FINNHUB_API_KEY=...          # 60 req/min free
```

## 3. First analysis run

Smoke-test the agent pipeline on a single ticker. No broker setup needed yet.

```bash
uv run tradingagents
# or: python -m cli.main
```

Pick a ticker (e.g. `NVDA`), an analysis date, your LLM provider, research depth. Wait for the analysts → researchers → trader → risk council → portfolio manager pipeline to complete. Output lands in `reports/<TICKER>_<TIMESTAMP>/` and the run is indexed in `~/.tradingagents/db/analyses.db`.

If this works, the agent plane is healthy. The data plane (M1 ledger) is independent — wire it up next.

## 4. Wire up the IBKR ledger (M1)

Required only if you want to track real positions. Read [`docs/setup/IBKR-SETUP.md`](setup/IBKR-SETUP.md) — this walks you through:

1. Confirming the three Flex Queries exist in IBKR Account Management.
2. Generating the Flex Web Service token.
3. Capturing the three query IDs.
4. Populating `.env` (`IBKR_FLEX_TOKEN`, `IBKR_FLEX_QUERY_ID_*`).

For the route-backed performance, risk, mandate, and backcast dashboard, also
see [`docs/subsystems/PORTFOLIO-ANALYTICS.md`](subsystems/PORTFOLIO-ANALYTICS.md).
5. Smoke-testing with a `--dry-run` pull.
6. First real pulls (CSV bootstrap → YTD seed → daily reconcile).

After step 6, `sqlite3 ~/.tradingagents/db/ledger.db "SELECT count(*) FROM ledger_trades;"` should return your trade count.

## 5. Daily flow (manual until M8)

```bash
# Today's executions + yesterday's positions
uv run python -m tradingagents.storage.ledger_pull --kind tcf
uv run python -m tradingagents.storage.ledger_pull --kind activity-daily

# Rebuild snapshot + reconcile against broker
uv run python -m tradingagents.storage.ledger_snapshot --account U... --as-of YYYY-MM-DD
uv run python -m tradingagents.storage.ledger_reconcile --account U... --as-of YYYY-MM-DD --from-pull <run_id>
```

If reconciliation reports `BLOCKER=0`, the ledger is in sync.

## How the codebase is organized

Two graph sources cover the whole tree (982 nodes / 1476 links). **Always query the graph before grepping** for code-structure questions. See [`CLAUDE.md`](../CLAUDE.md) for the workflow.

Top-level layout:

```
tradingagents/
  agents/         # analyst / researcher / trader / risk / portfolio agents
  graph/          # LangGraph orchestration of the agent pipeline
  llm_clients/    # provider adapters (OpenAI, Anthropic, Bedrock, Azure, ...)
  dataflows/      # market-data vendors + IBKR ingestion
    ibkr/         # M1: Flex Web Service client, parsers, models
  storage/        # SQLite stores: analyses.db (research), ledger.db (M1 broker truth)
cli/              # interactive CLI (questionary + rich)
web/              # FastAPI backend + React frontend
docs/             # this directory
reports/          # analysis output (generated)
~/.tradingagents/ # user data (DBs, raw XML, caches, memory log)
```

## Reading order by goal

- "I want to add a new LLM provider" → [`subsystems/LLM-CLIENTS.md`](subsystems/LLM-CLIENTS.md).
- "I want to add a new market-data vendor" → [`subsystems/DATA-VENDORS.md`](subsystems/DATA-VENDORS.md).
- "I want to add a new agent" → [`subsystems/AGENT-GRAPH.md`](subsystems/AGENT-GRAPH.md).
- "I want to debug a stuck run" → [`subsystems/ANALYSIS-WORKER.md`](subsystems/ANALYSIS-WORKER.md) + checkpoint resume in [`README.md`](../README.md).
- "I want to understand the rating logic" → [`subsystems/SIGNAL-RATING.md`](subsystems/SIGNAL-RATING.md).
- "I want to know how cross-run memory works" → [`subsystems/MEMORY-REFLECTION.md`](subsystems/MEMORY-REFLECTION.md).
- "I want to add a CLI command" → [`subsystems/CLI.md`](subsystems/CLI.md).
- "I want to extend the web UI" → [`subsystems/WEB-BACKEND.md`](subsystems/WEB-BACKEND.md).
- "I want to extend the ledger" → [`subsystems/M1-LEDGER.md`](subsystems/M1-LEDGER.md).
- "I want to ship M2" → [`ROADMAP.md`](ROADMAP.md) Phase 2 + [`ARCHITECTURE.md`](ARCHITECTURE.md) §M2.

## Where to look when something breaks

| Symptom | Where |
|---------|-------|
| Agent run hangs / errors | `reports/<TICKER>_<TS>/` (partial outputs) + `~/.tradingagents/db/analyses.db` |
| LLM provider auth fails | `tradingagents/llm_clients/factory.py` + your `.env` |
| Market-data vendor returns empty | `tradingagents/dataflows/<vendor>.py` + check API key tier |
| Flex pull fails | `~/.tradingagents/ledger/flex_xml/<run_id>.xml` + `flex_pulls.error_message` |
| Ledger looks wrong | `sqlite3 ~/.tradingagents/db/ledger.db ...` (see [`subsystems/M1-LEDGER.md`](subsystems/M1-LEDGER.md)) |
| Reconciliation BLOCKER | `reconciliation_log` rows for the as-of date |

## Next

You're set. Pick a milestone in [`ROADMAP.md`](ROADMAP.md) or open the subsystem you want to extend.
