# Signal Processing & Rating

**Status**: shipped
**Graph community**: 16 (Signal Processing & Rating)

## Purpose

Deterministically extract the final 5-tier portfolio rating from the Portfolio Manager's structured decision. The Portfolio Manager already produces a typed `PortfolioDecision` via the LLM's structured-output mode; the rating is therefore guaranteed to be present in the rendered markdown as a `**Rating**: X` header. This layer reads it back out with a regex-based parser — no second LLM call, no provider variance, no failure mode beyond "no rating word in the text" (which falls through to a `Hold` default).

## The 5-tier rating

Source: `tradingagents/agents/utils/rating.py` (`RATINGS_5_TIER`) and `tradingagents/agents/schemas.py` (`PortfolioRating`).

| Tier | Meaning | Triggered when |
|------|---------|----------------|
| `Buy` | Most bullish; full conviction long. | PM/RM picks `BUY` in `PortfolioRating`, or text contains "Rating: Buy". |
| `Overweight` | Constructive; size above a neutral weight. | PM/RM picks `OVERWEIGHT`, or text contains "Rating: Overweight". |
| `Hold` | Balanced; no directional edge. Also the default when no rating word is found. | PM/RM picks `HOLD`, text contains "Rating: Hold", or `parse_rating` finds no recognised tier. |
| `Underweight` | Cautious; size below neutral. | PM/RM picks `UNDERWEIGHT`, or text contains "Rating: Underweight". |
| `Sell` | Most bearish; exit / short. | PM/RM picks `SELL`, or text contains "Rating: Sell". |

The same vocabulary is shared by the Research Manager (`ResearchPlan.recommendation`), the Portfolio Manager (`PortfolioDecision.rating`), the signal processor, and the memory log's rating tag. Centralising it in `rating.py` prevents drift between those call sites.

## 3-tier transaction direction

The Trader uses a narrower scale because position sizing and the Overweight / Underweight nuance happen later at the Portfolio Manager. Source: `tradingagents/agents/schemas.py` (`TraderAction`).

| Action | Meaning |
|--------|---------|
| `Buy` | Execute a long entry this round. |
| `Hold` | No transaction this round. |
| `Sell` | Execute an exit / short this round. |

`TraderProposal.action` carries this enum, and `render_trader_proposal` emits both a `**Action**: <value>` line and a trailing `FINAL TRANSACTION PROPOSAL: **<VALUE>**` line preserved for the analyst stop-signal text and any external grep callers.

## Flow

```
PortfolioManager --(structured)--> PortfolioDecision (PortfolioRating enum + reasoning)
                                       |
                                       v
                                   render_pm_decision() ---> "**Rating**: X\n..."
                                       |
                                       v
                                   parse_rating() ---> Buy/Overweight/Hold/Underweight/Sell
                                       |
                                       v
                                   SignalProcessor.process_signal(state) ---> final string
```

The structured-output path is wrapped by `bind_structured` / `invoke_structured_or_freetext` in `tradingagents/agents/utils/structured.py`. If a provider does not support `with_structured_output`, the agent falls back to free-text generation; the rendered markdown still carries the same `**Rating**: X` header shape, so `parse_rating` continues to work.

`parse_rating` uses a two-pass strategy:

1. Match an explicit `Rating: X` label (tolerant of markdown bold around the label or value, and of either `:` or `-` as separator) via `_RATING_LABEL_RE`.
2. Fall back to the first 5-tier rating word found anywhere in the text (split on whitespace, stripped of `*:.,`).

If neither pass finds a recognised tier, the function returns the `default` argument (`"Hold"` unless the caller overrides it).

## Why no LLM call here

`SignalProcessor` does not invoke the LLM it was constructed with. The `quick_thinking_llm` constructor argument is accepted purely for backwards compatibility with older callers; it is stored on `self.quick_thinking_llm` and never used.

This is a hard invariant — `tests/test_signal_processing.py::TestSignalProcessor::test_makes_no_llm_calls` constructs a `MagicMock` LLM, hands it to `SignalProcessor`, calls `process_signal`, and asserts both:

- `llm.invoke.assert_not_called()`
- `llm.with_structured_output.assert_not_called()`

If a future change reintroduces an LLM call inside the rating extraction layer, that test fails. The rationale: the Portfolio Manager's structured output already commits the model to a `PortfolioRating` enum value, so a second-pass extraction would only add provider variance, latency, and cost — for zero information gain.

## Code map

| Layer | File | Role |
|-------|------|------|
| Rating vocabulary + parser | `tradingagents/agents/utils/rating.py` | `RATINGS_5_TIER` tuple, `_RATING_LABEL_RE`, `parse_rating(text, default="Hold")`. |
| Schemas | `tradingagents/agents/schemas.py` | `PortfolioRating` (5-tier enum), `TraderAction` (3-tier enum), `ResearchPlan`, `TraderProposal`, `PortfolioDecision`. |
| Renderers | `tradingagents/agents/schemas.py` | `render_research_plan`, `render_trader_proposal`, `render_pm_decision` — Pydantic instance to markdown with the canonical `**Rating**: X` / `**Recommendation**: X` / `**Action**: X` headers. |
| Structured-output plumbing | `tradingagents/agents/utils/structured.py` | `bind_structured`, `invoke_structured_or_freetext` — wraps the LLM with `with_structured_output(Schema)` and falls back to free-text on failure. |
| Signal processor | `tradingagents/graph/signal_processing.py` | `SignalProcessor.process_signal(full_signal: str) -> str`; thin adapter that delegates to `parse_rating`. |
| Tests | `tests/test_signal_processing.py` | `TestParseRating` (label and fallback cases, all five tiers, custom default) and `TestSignalProcessor` (no-LLM invariant, default-when-absent). |
| Tests | `tests/test_structured_agents.py` | `TestRenderTraderProposal`, `TestRenderResearchPlan`, `TestTraderAgent`, `TestResearchManagerAgent` — render shape and structured-vs-fallback paths for the agents that produce input to this layer. |

## Adding a new tier

If a sixth tier ever needs to land (e.g. "Strong Buy"), four edits:

1. **Enum** — add the member to `PortfolioRating` in `tradingagents/agents/schemas.py`.
2. **Parser vocabulary** — add the title-cased string to `RATINGS_5_TIER` in `tradingagents/agents/utils/rating.py` (rename the tuple if the count changes). `_RATING_SET` is built from the tuple, so the regex path picks it up automatically.
3. **Prompt template** — extend the rating-scale guidance in the Research Manager and Portfolio Manager prompts so the model knows when to pick the new tier. `tests/test_structured_agents.py::TestResearchManagerAgent::test_prompt_uses_5_tier_rating_scale` lists the tiers it expects in the prompt — update it.
4. **Tests** — extend `TestParseRating::test_all_five_tiers_recognised` to cover the new tier, and add an explicit-label case.

The `TraderAction` 3-tier enum is intentionally separate; new portfolio tiers do not require Trader-side changes.

## Where to look when something breaks

- `SignalProcessor.process_signal` returns `"Hold"` on a non-trivial decision → the rendered markdown does not contain a recognised rating word. Inspect the raw PM output: confirm `render_pm_decision` ran (structured path succeeded) and that the `**Rating**: X` header is present. If the agent fell back to free text, the model may have skipped the header.
- Rating mismatches PM reasoning prose → `parse_rating`'s first pass matched the explicit label, which always wins over prose. The label is the source of truth; if it disagrees with the prose, fix the upstream prompt or the structured-output schema, not the parser.
- LLM call appears in a stack trace through `signal_processing.py` → regression. `TestSignalProcessor::test_makes_no_llm_calls` should have caught it; confirm the test is still in the suite and that nothing has been added to `SignalProcessor.process_signal` beyond the `parse_rating` delegation.
- Provider raises on `with_structured_output` → `bind_structured` logs a warning and the agent falls back to free-text generation for every call. The rating extraction itself still works as long as the model emits the `**Rating**: X` header; if it does not, tighten the free-text prompt or switch providers.
- New tier added but parser still returns `Hold` for it → `RATINGS_5_TIER` was not updated, so `_RATING_SET` does not contain the new word and both passes of `parse_rating` reject it.
