# Agent Graph — LangGraph Orchestration

**Status**: live (upstream framework, retained as-is for stock-level analysis)
**Graph community**: 2 (Trading Graph Orchestration), 10 (Structured Agent Outputs), 13 (Researcher Agent Wiring)

## Purpose

Per-ticker decision pipeline. Given a `(company, trade_date)` pair, run a fixed LangGraph workflow that gathers four parallel research reports, runs a bull-vs-bear debate, distills a research plan, drafts a transaction proposal, stress-tests it through a three-way risk debate, and emits a final 5-tier portfolio rating with a markdown rationale. Lives untouched from upstream; M3+ wraps this graph rather than rewriting it.

## Architecture

```
                        START
                          │
                          ▼
    ┌─────────────────────────────────────────────┐
    │ Analyst pool (sequential per selected_analysts) │
    │                                                 │
    │   Market ──► Social ──► News ──► Fundamentals  │
    │     │tools    │tools    │tools     │tools       │
    │     └────┬────┘         └─────┬────┘            │
    │       Msg Clear            Msg Clear            │
    └─────────────────────────────────────────────┘
                          │
                          ▼
            ┌──── Bull Researcher ◄──┐
            │           │            │
            │ (count < 2·R)          │ (count < 2·R)
            ▼           ▼            │
    Research Manager  Bear Researcher ┘
            │           │
            │ (count ≥ 2·R)
            ▼
        Research Manager  ──► Trader ──► Aggressive Analyst
                                              │
                            ┌─────────────────┴─────────────────┐
                            ▼                                   ▼
                  Conservative Analyst ──► Neutral Analyst ──► Aggressive ...
                            │                                   │
                            └────── (count ≥ 3·R) ──► Portfolio Manager ──► END
```

Stages:

1. **Analyst pool** — Each selected analyst is a tool-using LLM node followed by a `tools_<type>` ToolNode and a `Msg Clear <type>` node that wipes the messages buffer before the next analyst starts. Reports land on the shared state (`market_report`, `sentiment_report`, `news_report`, `fundamentals_report`).
2. **Researcher debate** — Bull and Bear take turns (state machine on `investment_debate_state.current_response`) until `count >= 2 * max_debate_rounds`, then `should_continue_debate` routes to the Research Manager. Each turn appends to per-side history and the shared `history`.
3. **Research Manager** — Reads the full debate `history`, emits a `ResearchPlan` (recommendation + rationale + strategic actions), rendered to markdown into `investment_plan`.
4. **Trader** — Reads `investment_plan` only (not the analyst reports directly), emits a `TraderProposal` (action + reasoning + optional entry/stop/sizing), rendered into `trader_investment_plan` plus an `AIMessage` so the debate loop downstream still sees a message. Always routes to Aggressive Analyst.
5. **Risk debate** — Three-way rotation Aggressive → Conservative → Neutral → Aggressive ... driven by `risk_debate_state.latest_speaker`. Stops when `count >= 3 * max_risk_discuss_rounds`.
6. **Portfolio Manager** — Synthesises the risk debate plus the research plan, the trader's proposal, and any injected `past_context`, emits a `PortfolioDecision` (rating + executive summary + investment thesis + optional price target / horizon), rendered into `final_trade_decision`.

Wiring lives in [`tradingagents/graph/setup.py`](../../tradingagents/graph/setup.py); routing functions in [`tradingagents/graph/conditional_logic.py`](../../tradingagents/graph/conditional_logic.py).

## Code map

| Layer | File | Role |
|-------|------|------|
| Orchestrator | `tradingagents/graph/trading_graph.py` | `TradingAgentsGraph` god class. Wires LLM clients, tool nodes, components; exposes `propagate(company, date)` and `process_signal`. |
| Graph builder | `tradingagents/graph/setup.py` | `GraphSetup.setup_graph(selected_analysts)` builds the `StateGraph(AgentState)` and returns the uncompiled workflow. |
| State factory | `tradingagents/graph/propagation.py` | `Propagator.create_initial_state` seeds `AgentState`; `get_graph_args` sets `recursion_limit` and stream mode. |
| Routing | `tradingagents/graph/conditional_logic.py` | `should_continue_<analyst>` (tools-or-clear), `should_continue_debate` (bull/bear/manager), `should_continue_risk_analysis` (aggressive/conservative/neutral/manager). |
| Checkpointing | `tradingagents/graph/checkpointer.py` | Per-ticker SQLite `SqliteSaver`; deterministic `thread_id(ticker, date)`; clear/has helpers. |
| Reflection | `tradingagents/graph/reflection.py` | `Reflector.reflect_on_final_decision` — 2-4 sentence post-outcome reflection used by deferred memory-log resolution. |
| Signal | `tradingagents/graph/signal_processing.py` | `SignalProcessor.process_signal` — extracts the 5-tier rating from the PM's rendered markdown via deterministic regex (`tradingagents.agents.utils.rating.parse_rating`). |
| Agent exports | `tradingagents/agents/__init__.py` | Single import surface for every `create_*` factory consumed by `setup.py`. |
| Analysts | `tradingagents/agents/analysts/{market,social_media,news,fundamentals}_analyst.py` | Tool-using LLM nodes; each writes its `*_report` field. |
| Researchers | `tradingagents/agents/researchers/{bull,bear}_researcher.py` | Free-text debate; updates `investment_debate_state`. |
| Research Manager | `tradingagents/agents/managers/research_manager.py` | Structured `ResearchPlan`. |
| Trader | `tradingagents/agents/trader/trader.py` | Structured `TraderProposal`. |
| Risk debators | `tradingagents/agents/risk_mgmt/{aggressive,conservative,neutral}_debator.py` | Free-text three-way debate; updates `risk_debate_state`. |
| Portfolio Manager | `tradingagents/agents/managers/portfolio_manager.py` | Structured `PortfolioDecision`; injects `past_context` lessons when present. |
| State schema | `tradingagents/agents/utils/agent_states.py` | `AgentState` (extends `MessagesState`), `InvestDebateState`, `RiskDebateState` TypedDicts. |
| Tool surface | `tradingagents/agents/utils/agent_utils.py` | Re-exports `get_stock_data`, `get_indicators`, `get_news`, `get_fundamentals`, etc. from per-domain modules; also defines `create_msg_delete` (analyst message-buffer reset). |
| Pydantic schemas | `tradingagents/agents/schemas.py` | `ResearchPlan`, `TraderProposal`, `PortfolioDecision` + `PortfolioRating`/`TraderAction` enums + `render_*` markdown helpers. |
| Structured-output helper | `tradingagents/agents/utils/structured.py` | `bind_structured` (provider-aware `with_structured_output`) and `invoke_structured_or_freetext` (graceful free-text fallback). |

## State

`AgentState` extends LangGraph's `MessagesState` and carries:

| Field | Written by | Notes |
|-------|------------|-------|
| `messages` | analysts (tool calls), Trader, `Msg Clear` nodes | Cleared between analysts via `create_msg_delete()`, which removes every prior message and pushes a single `HumanMessage("Continue")` placeholder for Anthropic compatibility. |
| `company_of_interest`, `trade_date` | `Propagator.create_initial_state` | Immutable per run; used by every agent for `build_instrument_context`. |
| `market_report`, `sentiment_report`, `news_report`, `fundamentals_report` | matching analyst | Set only when the analyst stops calling tools (final-message path). |
| `investment_debate_state` | bull/bear/research_manager | `{bull_history, bear_history, history, current_response, judge_decision, count}`. |
| `investment_plan` | Research Manager | Markdown-rendered `ResearchPlan`. |
| `trader_investment_plan` | Trader | Markdown-rendered `TraderProposal` (ends with `FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL**`). |
| `risk_debate_state` | aggressive/conservative/neutral/portfolio_manager | `{aggressive_history, conservative_history, neutral_history, history, latest_speaker, current_*_response, judge_decision, count}`. |
| `final_trade_decision` | Portfolio Manager | Markdown-rendered `PortfolioDecision`; `SignalProcessor.process_signal` parses the rating out of this. |
| `past_context` | injected at run start by `TradingAgentsGraph._run_graph` | Memory-log lessons (same-ticker decisions + cross-ticker insights), read only by the Portfolio Manager. |

**Checkpoint semantics.** When `checkpoint_enabled: True`, the orchestrator recompiles the workflow with a `SqliteSaver` backed by a per-ticker DB at `{data_cache_dir}/checkpoints/{TICKER}.db` (see [`checkpointer.py`](../../tradingagents/graph/checkpointer.py)). Resume key is `thread_id = sha256("{TICKER}:{date}")[:16]` — same `(ticker, date)` resumes from the last persisted node, a different date starts fresh. Successful runs call `clear_checkpoint` so stale state cannot poison the next run; per-ticker DB isolation means concurrent tickers do not contend on the same SQLite file.

## Structured outputs

Three agents emit Pydantic models via provider-native structured output, then render back to markdown so the rest of the system continues to consume the same shape:

| Agent | Schema | Rendered into | Rendering helper |
|-------|--------|---------------|------------------|
| Research Manager | `ResearchPlan(recommendation, rationale, strategic_actions)` | `state.investment_plan` | `render_research_plan` |
| Trader | `TraderProposal(action, reasoning, entry_price?, stop_loss?, position_sizing?)` | `state.trader_investment_plan` | `render_trader_proposal` (preserves the trailing `FINAL TRANSACTION PROPOSAL: **...**` line) |
| Portfolio Manager | `PortfolioDecision(rating, executive_summary, investment_thesis, price_target?, time_horizon?)` | `state.final_trade_decision` | `render_pm_decision` (always emits a `**Rating**: X` line that `parse_rating` can read deterministically) |

All three call sites go through `invoke_structured_or_freetext` in [`agents/utils/structured.py`](../../tradingagents/agents/utils/structured.py): `bind_structured` wraps the LLM with `with_structured_output(Schema)` at agent-creation time; if the provider does not support it (e.g. older Ollama models, raising `NotImplementedError` / `AttributeError`), the binding is skipped and every call uses free-text generation. If the structured invocation itself fails at runtime (malformed JSON, transient provider error), the helper logs a warning and falls back to a single `llm.invoke(prompt)` so the pipeline never blocks.

The four analyst nodes and the five debate nodes (bull, bear, aggressive, conservative, neutral) are intentionally free-text — their value is in the conversational reasoning the downstream nodes read.

## Configuration knobs

Read from `DEFAULT_CONFIG` in [`tradingagents/default_config.py`](../../tradingagents/default_config.py); overridable per `TradingAgentsGraph(config=...)`.

| Knob | Default | Effect |
|------|---------|--------|
| `max_debate_rounds` | `1` | Bull/Bear loop terminates when `investment_debate_state.count >= 2 * max_debate_rounds`. With `1`, that is one bull turn + one bear turn. |
| `max_risk_discuss_rounds` | `1` | Aggressive/Conservative/Neutral loop terminates when `risk_debate_state.count >= 3 * max_risk_discuss_rounds`. With `1`, one turn each. |
| `selected_analysts` (ctor arg, not config) | `["market", "social", "news", "fundamentals"]` | Order matters: the first analyst is wired to `START`, the rest run in list order, and the last one's `Msg Clear` flows into Bull Researcher. Empty list raises `ValueError` in `setup_graph`. |
| `checkpoint_enabled` | `False` | When true, `propagate` recompiles the workflow with a `SqliteSaver` and injects `thread_id` into the LangGraph config. Successful runs clear the checkpoint. |
| `deep_think_llm` / `quick_think_llm` | `gpt-5.4` / `gpt-5.4-mini` | Quick model drives analysts, researchers, trader, risk debators, and the reflector/signal processor. Deep model drives Research Manager and Portfolio Manager only (see `setup.py` lines 92-101). |
| `llm_provider` | `openai` | Selects the LangChain client; `_get_provider_kwargs` adds provider-specific thinking flags (`google_thinking_level`, `openai_reasoning_effort`, `anthropic_effort`). |
| `max_recur_limit` | `100` | Forwarded into `Propagator.get_graph_args` as LangGraph's `recursion_limit`. |

## Where to look when something breaks

- **Graph not progressing past an analyst** — Tool call loop. Inspect the last `AIMessage.tool_calls` in `state["messages"]`; the analyst stays in the tool loop until it produces a tool-call-free response. If the model never stops calling tools, lower the analyst's tool list or check `recursion_limit` in `propagation.py`.
- **Researcher debate looping forever** — `should_continue_debate` checks `investment_debate_state["count"] >= 2 * max_debate_rounds`. If `count` is not incrementing, confirm the bull/bear node returned a `count` field (both nodes do `count + 1`); a `KeyError` on `count` would surface here.
- **Risk debate stuck on one speaker** — `should_continue_risk_analysis` uses `latest_speaker.startswith("Aggressive" | "Conservative")`. If a debator forgets to set `latest_speaker`, routing collapses to the default branch (Aggressive Analyst) and the loop can stall — grep the debator file for the literal string.
- **Structured output parse failure** — Look for `Portfolio Manager: structured-output invocation failed` / `Research Manager: ...` / `Trader: ...` warnings in logs (emitted by `invoke_structured_or_freetext`). The pipeline still produces a markdown answer via the free-text retry, but `parse_rating` may default to `Hold` if the rendered text lacks a `**Rating**:` header — verify in the saved state log under `{results_dir}/{TICKER}/TradingAgentsStrategy_logs/full_states_log_{date}.json`.
- **Checkpoint resume not picking up** — Run `python -c "from tradingagents.graph.checkpointer import has_checkpoint; print(has_checkpoint('<data_cache_dir>', '<TICKER>', '<DATE>'))"`. If `False`, either `checkpoint_enabled` was off when the crash happened, or `clear_checkpoint` already ran (it fires on successful completion). The DB lives at `{data_cache_dir}/checkpoints/{TICKER}.db`.
- **Wrong rating extracted** — `SignalProcessor.process_signal` is just `parse_rating(text)`. The PM's render always emits `**Rating**: X`; if the PM fell back to free text (see warning log) the header may be missing. Read `final_trade_decision` directly from the state log.
- **Reflection never resolves** — `_resolve_pending_entries` only resolves same-ticker pending entries on the next run for that ticker, and silently skips entries whose `yfinance` price data is not yet available (too recent / delisted / network error). Cross-ticker entries accumulate until that ticker is re-run.
- **Ledger / cycle-context concerns** — Out of scope here; see [M1-LEDGER.md](M1-LEDGER.md) and the M2 cycle-context doc.
