# Memory & Reflection

**Status**: shipped (upstream v0.2.4, carried into the fork)
**Graph community**: 0 (Memory Log & Reflection Tests) — 73 nodes, the largest community in `graphify-out/graph.json`. Centred on `make_log()` and `TradingMemoryLog`.

## Purpose

Cross-run learning. Each new analysis run for a ticker carries forward what the previous runs decided and what actually happened: realised return, alpha vs SPY, and a one-paragraph reflection. The Portfolio Manager prompt sees recent same-ticker decisions plus recent cross-ticker lessons before it speaks, so each run builds on prior outcomes instead of restarting from zero.

This is orthogonal to checkpoint resume: checkpoints save state *within* a run, memory carries state *across* runs. See [Relationship to checkpoints](#relationship-to-checkpoints) below.

## What is persisted

A single append-only markdown file at `~/.tradingagents/memory/trading_memory.md`. One block per completed run, separated by an HTML-comment delimiter (`<!-- ENTRY_END -->`) that an LLM cannot accidentally produce in prose output, so a `---` markdown rule inside a decision body never corrupts entry boundaries.

Each entry has two phases:

**Pending** — written at the end of `propagate()`, before the realised return is known:

```
[2026-01-10 | NVDA | Buy | pending]

DECISION:
{full final_trade_decision markdown from the Portfolio Manager}
```

**Resolved** — rewritten on the next same-ticker run, once price data exists:

```
[2026-01-10 | NVDA | Buy | +4.2% | +2.1% | 5d]

DECISION:
{unchanged}

REFLECTION:
{2-4 sentence prose from the Reflector}
```

The tag fields are `date | ticker | rating | raw_return | alpha_return | holding_days`. Returns are formatted `+X.Y%` with explicit sign (so `-3.2%` and `+0.0%` are both unambiguous). The rating is one of `Buy / Overweight / Hold / Underweight / Sell`, parsed from the PM's `**Rating**: X` line by `tradingagents/agents/utils/rating.py::parse_rating`. The parser handles markdown bold around either the label or the value, numbered-list prefixes, and ignores conflicting rating words appearing earlier in prose; if no `Rating:` line is present it falls back to `Hold`.

Pending entries are idempotent on `(date, ticker)` — re-running the same analysis does not create duplicates (`memory.py::store_decision` does a fast raw-text scan for `[date | ticker | … | pending]` before appending).

Resolution is atomic: `update_with_outcome` and `batch_update_with_outcomes` write the full new file content to a `.tmp` sibling and then `os.replace()` onto the live path, so a crash mid-write cannot leave a half-rewritten log. A pre-existing stale `.tmp` is overwritten, not honoured.

## Reflection lifecycle

Reflection is **deferred**. The PM produces a decision today; the realised return only exists 5 trading days later. So reflection happens on the *next* run for the same ticker, not at the end of the run that produced the decision.

```
Run T (ticker=NVDA, date=D)
  -> graph.invoke() produces final_trade_decision
  -> _run_graph() calls memory_log.store_decision(NVDA, D, decision)
     -> appends "[D | NVDA | Buy | pending]" + DECISION block
  -> SignalProcessor.process_signal() extracts the rating for the caller

Run T+1 (ticker=NVDA, date=D+N)
  -> propagate() calls _resolve_pending_entries(NVDA) FIRST, before the graph runs
     -> for each pending NVDA entry:
          _fetch_returns(ticker, date)
            -> yfinance: stock close + SPY close, raw_return, alpha = raw - spy_ret
            -> returns (None, None, None) if too recent / delisted / network error
          Reflector.reflect_on_final_decision(decision, raw, alpha)
            -> 2-4 sentence prose via quick_thinking_llm
     -> memory_log.batch_update_with_outcomes(updates)
        -> single atomic temp-file + os.replace() write
  -> graph.invoke() runs as normal, sees resolved entries via past_context
```

`_fetch_returns` requests a `holding_days + 7` window from yfinance (default 5 + 7 = 12 calendar days) so weekends and holidays don't truncate a 5-trading-day measurement, and clamps the actual lookup index to whatever data is present for *both* the stock and SPY (so a SPY history shorter than the stock history never raises `IndexError`).

Entries whose price data isn't ready yet stay `pending` and are retried on the next run — the entry is skipped, not dropped. Entries for tickers that are never re-analysed accumulate as pending; that is by design. The only cost is one yfinance round-trip per pending same-ticker entry on every run.

Cross-ticker pending entries are *not* resolved by `_resolve_pending_entries`: the trade-off is documented in the source — only same-ticker entries are eligible per run, on the assumption that the user re-analyses tickers they care about often enough.

### Reflector prompt contract

The Reflector system prompt (`reflection.py::_get_log_reflection_prompt`) constrains output to exactly 2-4 sentences of plain prose, no bullets, no headers, no markdown. It asks the LLM to cover, in order: (1) was the directional call correct, citing the alpha figure; (2) which part of the investment thesis held or failed; (3) one concrete lesson to apply next time. The output is stored verbatim in the log and re-read by future analysts, so the prompt is explicit that every word must earn its place. The user message contains only the raw return, alpha vs SPY, and the full final decision — the rest of the run state (analyst reports, debate history) is intentionally excluded; the final_trade_decision already synthesises it.

## Injection into the next run

Before the graph executes, `_run_graph()` calls `memory_log.get_past_context(company_name)` (`tradingagents/graph/trading_graph.py:310`) and threads the result into the initial state under the `past_context` key (`Propagator.create_initial_state`). The Portfolio Manager node reads it from state and renders it into its prompt:

```python
# tradingagents/agents/managers/portfolio_manager.py:35-40
past_context = state.get("past_context", "")
lessons_line = (
    f"- Lessons from prior decisions and outcomes:\n{past_context}\n"
    if past_context
    else ""
)
```

`get_past_context` returns two sections (defaults `n_same=5`, `n_cross=3`):

- **Past analyses of {ticker}** — the 5 most recent resolved entries for the same ticker, full DECISION + REFLECTION.
- **Recent cross-ticker lessons** — the 3 most recent resolved entries for *other* tickers, REFLECTION only (DECISION omitted to keep the context window small; if no reflection exists the first 300 chars of the decision are used as a fallback).

Pending entries are excluded from injection — only resolved entries with a known outcome are surfaced. If the log is empty or contains only pending entries, the entire `Lessons from prior decisions` line is omitted from the prompt, so the PM never sees an empty header.

## Code map

| Layer | File | Role |
|-------|------|------|
| Storage | `tradingagents/agents/utils/memory.py` | `TradingMemoryLog` class. `store_decision`, `update_with_outcome`, `batch_update_with_outcomes`, `get_pending_entries`, `get_past_context`, `load_entries`. Atomic writes via temp-file + `os.replace()`. |
| Rating parser | `tradingagents/agents/utils/rating.py` | `parse_rating(text)` — deterministic 5-tier extraction from PM markdown. Used by both `store_decision` (tagging) and `SignalProcessor` (caller return value). |
| Reflector | `tradingagents/graph/reflection.py` | `Reflector.reflect_on_final_decision(decision, raw_return, alpha_return)` — single LLM call producing 2-4 sentences of prose. System prompt in `_get_log_reflection_prompt`. |
| Return fetch | `tradingagents/graph/trading_graph.py::_fetch_returns` | yfinance round-trip for stock + SPY. Buffer of `+7 days` to absorb weekends/holidays. Returns `(None, None, None)` on insufficient data. |
| Resolution loop | `tradingagents/graph/trading_graph.py::_resolve_pending_entries` | Called at top of `propagate()`. Filters pending entries to current ticker only, fetches returns, calls Reflector, batch-writes. |
| State injection | `tradingagents/graph/trading_graph.py::_run_graph` | Calls `get_past_context()` and passes to `Propagator.create_initial_state(..., past_context=...)`. |
| PM prompt | `tradingagents/agents/managers/portfolio_manager.py` | Reads `state["past_context"]` and renders `- Lessons from prior decisions and outcomes:` block into the prompt. |
| Signal extraction | `tradingagents/graph/signal_processing.py` | `SignalProcessor.process_signal()` — returns the rating to the `propagate()` caller. Uses `parse_rating`, no extra LLM call. |
| Tests | `tests/test_memory_log.py` | `TestTradingMemoryLogCore`, `TestDeferredReflection`, `TestPortfolioManagerInjection`, `TestLegacyRemoval`. |

## Configuration

| Key | Env var | Default | Purpose |
|-----|---------|---------|---------|
| `memory_log_path` | `TRADINGAGENTS_MEMORY_LOG_PATH` | `~/.tradingagents/memory/trading_memory.md` | Override the log location. Set to a per-test path in tests; set to a project-local path for multiple isolated portfolios. |
| `memory_log_max_entries` | — | `None` (unbounded) | Optional cap on resolved entries. When exceeded, the oldest resolved entries are pruned on the next write. **Pending entries are never pruned** regardless of cap. |

If `memory_log_path` resolves to falsy (e.g. `config=None` is passed to `TradingMemoryLog`), every method becomes a silent no-op — useful in tests that don't want the side-effect.

The defaults are wired in `tradingagents/default_config.py:9` and `:13`. The parent directory is created at `__init__` time, so the env-var path can point anywhere writable without a separate `mkdir`.

## Relationship to checkpoints

These two persistence layers are independent:

| | Memory log | Checkpoints |
|---|---|---|
| Scope | Across runs | Within one run |
| Storage | Single markdown file | Per-ticker SQLite (`~/.tradingagents/cache/checkpoints/<TICKER>.db`) |
| Lifetime | Permanent (subject to optional `max_entries` rotation) | Cleared on successful completion |
| Default | Always on | Opt-in via `--checkpoint` / `config["checkpoint_enabled"]` |
| Module | `tradingagents/agents/utils/memory.py` | `tradingagents/graph/checkpointer.py` |

A run can use both, neither, or either independently. A checkpoint-resumed run still calls `_resolve_pending_entries` from the top of `propagate()`, but the resolved entries are already in `past_context` if the resumed step is past the initial-state node, so re-resolution is idempotent. See README.md's "Persistence and Recovery" section for the user-facing view, and `tradingagents/graph/checkpointer.py` for the checkpoint internals.

## Where to look when something breaks

- **Memory log file is missing or empty after a run** → confirm `memory_log_path` resolves to a writable location: `python -c "from tradingagents.default_config import DEFAULT_CONFIG; print(DEFAULT_CONFIG['memory_log_path'])"`. If `config=None` was passed to `TradingMemoryLog`, the class is silently no-op.
- **Pending entry never resolves** → `_fetch_returns` is returning `(None, None, None)`. Causes: trade date too recent (need ≥2 yfinance bars for stock and SPY), ticker delisted, network error, or yfinance rate-limit. Check the WARNING log line `Could not resolve outcome for X on Y (will retry next run): ...`. The entry stays pending and retries on the next same-ticker run.
- **Cross-ticker entries pile up as pending** → expected. `_resolve_pending_entries` only resolves entries matching the current ticker. They resolve when that ticker is next analysed.
- **Alpha vs SPY column missing** → SPY history fetch failed independently of the stock fetch. Both must succeed for `_fetch_returns` to return non-None values; same retry-next-run behaviour applies. Verify SPY itself is reachable from yfinance: `python -c "import yfinance as yf; print(yf.Ticker('SPY').history(period='5d'))"`.
- **PM prompt has no `Lessons from prior decisions` block** → either the log is empty, contains only pending entries, or `past_context` is `""`. Verify with `TradingMemoryLog(config).get_past_context(ticker)` — an empty string means no resolved entries are eligible for injection.
- **Same-ticker entries not appearing in the prompt** → `get_past_context` reads in reverse insertion order. If your log has entries with future dates (e.g. seeded fixtures), they still appear because ordering is by file position, not the date field. Re-create the log if the order looks wrong.
- **Rating in tag does not match decision text** → the PM markdown lacks a parseable `Rating: X` line. `parse_rating` falls back to `Hold`. Fix the PM prompt or `render_pm_decision` rather than the log.
- **Log file looks corrupted (orphan `<!-- ENTRY_END -->`, partial JSON, etc.)** → inspect for a stale `trading_memory.tmp` sibling; the atomic-write contract is temp-file then `os.replace()`, so a crash mid-write should never leave the main file partial. If a `.tmp` exists, the previous write was interrupted; the next `update_with_outcome` will overwrite it.
- **Resolved entries dropping unexpectedly** → check `memory_log_max_entries` is not set lower than the number of resolved entries you expect to keep; rotation prunes the oldest resolved blocks first. Pending entries are exempt.
- **Need to wipe history without touching the codebase** → delete `~/.tradingagents/memory/trading_memory.md`. The next `store_decision` recreates it.
