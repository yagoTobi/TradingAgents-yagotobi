"""Pydantic schemas used by agents that produce structured output.

The framework's primary artifact is still prose: each agent's natural-language
reasoning is what users read in the saved markdown reports and what the
downstream agents read as context.  Structured output is layered onto the
three decision-making agents (Research Manager, Trader, Portfolio Manager)
so that:

- Their outputs follow consistent section headers across runs and providers
- Each provider's native structured-output mode is used (json_schema for
  OpenAI/xAI, response_schema for Gemini, tool-use for Anthropic)
- Schema field descriptions become the model's output instructions, freeing
  the prompt body to focus on context and the rating-scale guidance
- A render helper turns the parsed Pydantic instance back into the same
  markdown shape the rest of the system already consumes, so display,
  memory log, and saved reports keep working unchanged
"""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import List, Literal, Optional

from pydantic import BaseModel, Field, field_validator

# LLMs sometimes write a placeholder string ("None", "N/A", ...) into an optional
# numeric field instead of omitting it. Coerce those to None so the structured
# call validates instead of erroring (#1058). Pydantic still parses real numeric
# strings ("189.5") to float.
_NULLISH_FLOAT = {"", "none", "n/a", "na", "null", "nil", "-", "tbd", "unknown"}


def _coerce_optional_float(value):
    if isinstance(value, str) and value.strip().lower() in _NULLISH_FLOAT:
        return None
    return value


# Card schema version. Bump on backward-incompatible field changes.
CARD_SCHEMA_VERSION = "v1"


# ---------------------------------------------------------------------------
# Shared rating types
# ---------------------------------------------------------------------------


class PortfolioRating(str, Enum):
    """5-tier rating used by the Research Manager and Portfolio Manager."""

    BUY = "Buy"
    OVERWEIGHT = "Overweight"
    HOLD = "Hold"
    UNDERWEIGHT = "Underweight"
    SELL = "Sell"


class TraderAction(str, Enum):
    """3-tier transaction direction used by the Trader.

    The Trader's job is to translate the Research Manager's investment plan
    into a concrete transaction proposal: should the desk execute a Buy, a
    Sell, or sit on Hold this round.  Position sizing and the nuanced
    Overweight / Underweight calls happen later at the Portfolio Manager.
    """

    BUY = "Buy"
    HOLD = "Hold"
    SELL = "Sell"


class PositionAction(str, Enum):
    """What the desk should physically do with the position."""

    INITIATE = "initiate"
    ADD = "add"
    MAINTAIN = "maintain"
    TRIM = "trim"
    REDUCE = "reduce"
    EXIT = "exit"
    AVOID = "avoid"


# ---------------------------------------------------------------------------
# Research Manager
# ---------------------------------------------------------------------------


class ResearchPlan(BaseModel):
    """Structured investment plan produced by the Research Manager.

    Hand-off to the Trader: the recommendation pins the directional view,
    the rationale captures which side of the bull/bear debate carried the
    argument, and the strategic actions translate that into concrete
    instructions the trader can execute against.
    """

    recommendation: PortfolioRating = Field(
        description=(
            "The investment recommendation. Exactly one of Buy / Overweight / "
            "Hold / Underweight / Sell. Reserve Hold for situations where the "
            "evidence on both sides is genuinely balanced; otherwise commit to "
            "the side with the stronger arguments."
        ),
    )
    rationale: str = Field(
        description=(
            "Conversational summary of the key points from both sides of the "
            "debate, ending with which arguments led to the recommendation. "
            "Speak naturally, as if to a teammate."
        ),
    )
    strategic_actions: str = Field(
        description=(
            "Concrete steps for the trader to implement the recommendation, "
            "including position sizing guidance consistent with the rating."
        ),
    )


def render_research_plan(plan: ResearchPlan) -> str:
    """Render a ResearchPlan to markdown for storage and the trader's prompt context."""
    return "\n".join([
        f"**Recommendation**: {plan.recommendation.value}",
        "",
        f"**Rationale**: {plan.rationale}",
        "",
        f"**Strategic Actions**: {plan.strategic_actions}",
    ])


# ---------------------------------------------------------------------------
# Trader
# ---------------------------------------------------------------------------


class TraderProposal(BaseModel):
    """Structured transaction proposal produced by the Trader.

    The trader reads the Research Manager's investment plan and the analyst
    reports, then turns them into a concrete transaction: what action to
    take, the reasoning that justifies it, and the practical levels for
    entry, stop-loss, and sizing.
    """

    action: TraderAction = Field(
        description="The transaction direction. Exactly one of Buy / Hold / Sell.",
    )
    reasoning: str = Field(
        description=(
            "The case for this action, anchored in the analysts' reports and "
            "the research plan. Two to four sentences."
        ),
    )
    entry_price: float | None = Field(
        default=None,
        description="Optional entry price target in the instrument's quote currency.",
    )
    stop_loss: float | None = Field(
        default=None,
        description="Optional stop-loss price in the instrument's quote currency.",
    )
    position_sizing: str | None = Field(
        default=None,
        description="Optional sizing guidance, e.g. '5% of portfolio'.",
    )

    @field_validator("entry_price", "stop_loss", mode="before")
    @classmethod
    def _nullish_float_to_none(cls, v):
        return _coerce_optional_float(v)


def render_trader_proposal(proposal: TraderProposal) -> str:
    """Render a TraderProposal to markdown.

    The trailing ``FINAL TRANSACTION PROPOSAL: **BUY/HOLD/SELL**`` line is
    preserved for backward compatibility with the analyst stop-signal text
    and any external code that greps for it.
    """
    parts = [
        f"**Action**: {proposal.action.value}",
        "",
        f"**Reasoning**: {proposal.reasoning}",
    ]
    if proposal.entry_price is not None:
        parts.extend(["", f"**Entry Price**: {proposal.entry_price}"])
    if proposal.stop_loss is not None:
        parts.extend(["", f"**Stop Loss**: {proposal.stop_loss}"])
    if proposal.position_sizing:
        parts.extend(["", f"**Position Sizing**: {proposal.position_sizing}"])
    parts.extend([
        "",
        f"FINAL TRANSACTION PROPOSAL: **{proposal.action.value.upper()}**",
    ])
    return "\n".join(parts)


# ---------------------------------------------------------------------------
# Portfolio Manager
# ---------------------------------------------------------------------------


class Tranche(BaseModel):
    """One scale-in or scale-out tranche."""

    tranche_n: int = Field(
        description="Tranche ordinal: 1 for first, 2 for second, and so on."
    )
    size_pct: float = Field(
        description="Share of total intended position, expressed 0-100 (e.g., 30 for 30%)."
    )
    price_zone_low: Optional[float] = Field(
        default=None,
        description="Low end of the price zone where this tranche is intended to fill.",
    )
    price_zone_high: Optional[float] = Field(
        default=None,
        description="High end of the price zone. Equal to price_zone_low for a single price.",
    )
    trigger: Optional[str] = Field(
        default=None,
        description="Short trigger condition prose, e.g. 'at market', 'on confluence with VWMA $264', 'after Q2 print'.",
    )


class StopLoss(BaseModel):
    """Stop-loss specification."""

    kind: Optional[str] = Field(
        default=None,
        description="Stop type. One of 'mechanical' | 'technical' | 'structural' | 'tiered'.",
    )
    level: Optional[float] = Field(
        default=None,
        description="Trigger price.",
    )
    anchor: Optional[str] = Field(
        default=None,
        description="What the level is anchored to, e.g. '1.5x ATR', '200-day SMA', 'thesis invalidation'.",
    )


class HedgeLeg(BaseModel):
    """One options/derivatives hedge leg."""

    instrument: str = Field(
        description="Hedge instrument: 'put' | 'call' | 'collar' | 'spread'."
    )
    tenor_months: Optional[int] = Field(
        default=None,
        description="Tenor in months.",
    )
    otm_pct: Optional[float] = Field(
        default=None,
        description="Out-of-the-moneyness in percent (e.g., 8 for 8% OTM).",
    )
    notional_pct: Optional[float] = Field(
        default=None,
        description="Notional as a percentage of the underlying position (0-100).",
    )


class Catalyst(BaseModel):
    """A near-term event that could move the thesis either direction."""

    label: str = Field(description="Short label, e.g. 'Q2 earnings', 'Broadcom print', 'FOMC decision'.")
    date: Optional[str] = Field(
        default=None,
        description="ISO date if known, free-form ('next week') otherwise.",
    )
    kind: Optional[str] = Field(
        default=None,
        description="One of 'earnings' | 'regulatory' | 'macro' | 'proof_point' | 'other'.",
    )


class Risk(BaseModel):
    """A specific risk to the thesis."""

    label: str = Field(description="Short risk label.")
    severity: Optional[str] = Field(
        default=None,
        description="One of 'low' | 'medium' | 'high'.",
    )


class PriceLevels(BaseModel):
    """Numeric reference map shown on the recommendation card."""

    current: Optional[float] = Field(default=None, description="Current quote at decision time.")
    entry: Optional[float] = Field(default=None, description="Primary entry / Tranche 1 price.")
    target: Optional[float] = Field(default=None, description="Price target. Mirrors PortfolioDecision.price_target when set.")
    hard_stop: Optional[float] = Field(default=None, description="Hard trade stop price.")
    thesis_break: Optional[float] = Field(default=None, description="Thesis-invalidation level (often a weekly close below).")
    ma_200: Optional[float] = Field(default=None, description="200-day moving average reference, when material to the thesis.")
    prior_peak: Optional[float] = Field(default=None, description="Notable prior peak / resistance level.")


class PortfolioWeight(BaseModel):
    """Recommended sizing in portfolio terms."""

    min_pct: Optional[float] = Field(default=None, description="Lower bound of the recommended sizing range.")
    max_pct: Optional[float] = Field(default=None, description="Upper bound of the recommended sizing range.")
    unit: Optional[str] = Field(
        default=None,
        description="Unit for the sizing range. One of 'pct_nav' | 'pct_sleeve' | 'x_benchmark'.",
    )


class PortfolioDecision(BaseModel):
    """Structured output produced by the Portfolio Manager.

    The model fills every field as part of its primary LLM call; no separate
    extraction pass is required. Field descriptions double as the model's
    output instructions, so the prompt body only needs to convey context and
    the rating-scale guidance.

    The first five fields (rating through time_horizon) are rendered to the
    canonical decision.md markdown that downstream parsers, the memory log,
    and saved reports already consume. Fields below time_horizon are used to
    build the structured ``card.json`` artifact that drives the web UI and
    cloud DynamoDB storage; they do not change the markdown shape.
    """

    rating: PortfolioRating = Field(
        description=(
            "The final position rating. Exactly one of Buy / Overweight / Hold / "
            "Underweight / Sell, picked based on the analysts' debate."
        ),
    )
    executive_summary: str = Field(
        description=(
            "A concise action plan covering entry strategy, position sizing, "
            "key risk levels, and time horizon. Two to four sentences."
        ),
    )
    investment_thesis: str = Field(
        description=(
            "Detailed reasoning anchored in specific evidence from the analysts' "
            "debate. If prior lessons are referenced in the prompt context, "
            "incorporate them; otherwise rely solely on the current analysis."
        ),
    )
    price_target: float | None = Field(
        default=None,
        description="Optional target price in the instrument's quote currency.",
    )
    time_horizon: str | None = Field(
        default=None,
        description="Optional recommended holding period, e.g. '3-6 months'.",
    )

    # ---- Card fields (do not affect rendered markdown) ----
    position_action: Optional[PositionAction] = Field(
        default=None,
        description=(
            "What the desk should physically do with the position: initiate (open new), "
            "add (top up existing), maintain (no change), trim (reduce partially), "
            "reduce (cut harder), exit (close fully), or avoid (do not enter). "
            "Always set this when the rating implies a directional move."
        ),
    )
    tranches: Optional[List[Tranche]] = Field(
        default=None,
        description=(
            "Scale-in or scale-out tranches when the action plan splits the "
            "position across multiple price zones. Omit (leave null) for ratings "
            "that imply a single-shot or no-op action."
        ),
    )
    stop_loss: Optional[StopLoss] = Field(
        default=None,
        description="Stop-loss specification when applicable.",
    )
    hedging: Optional[List[HedgeLeg]] = Field(
        default=None,
        description="Options or derivatives hedges associated with the position. Omit when not part of the plan.",
    )
    catalysts: Optional[List[Catalyst]] = Field(
        default=None,
        description="Forward-looking catalysts that the desk should watch.",
    )
    risks: Optional[List[Risk]] = Field(
        default=None,
        description="Specific downside risks that could invalidate or weaken the thesis.",
    )
    price_levels: Optional[PriceLevels] = Field(
        default=None,
        description="Numeric reference map: current price, entry, target, hard stop, thesis-break, key MAs, prior peaks.",
    )
    portfolio_weight: Optional[PortfolioWeight] = Field(
        default=None,
        description="Recommended sizing range, expressed as %% of NAV, %% of sleeve, or x benchmark weight.",
    )

    @field_validator("price_target", mode="before")
    @classmethod
    def _nullish_float_to_none(cls, v):
        return _coerce_optional_float(v)


def render_pm_decision(decision: PortfolioDecision) -> str:
    """Render a PortfolioDecision back to the markdown shape the rest of the system expects.

    Memory log, CLI display, and saved report files all read this markdown,
    so the rendered output preserves the exact section headers (``**Rating**``,
    ``**Executive Summary**``, ``**Investment Thesis**``) that downstream
    parsers and the report writers already handle. Card-only fields
    (tranches, stop_loss, catalysts, risks, hedging, etc.) are deliberately
    excluded from the markdown to avoid changing the rendered shape.
    """
    parts = [
        f"**Rating**: {decision.rating.value}",
        "",
        f"**Executive Summary**: {decision.executive_summary}",
        "",
        f"**Investment Thesis**: {decision.investment_thesis}",
    ]
    if decision.price_target is not None:
        parts.extend(["", f"**Price Target**: {decision.price_target}"])
    if decision.time_horizon:
        parts.extend(["", f"**Time Horizon**: {decision.time_horizon}"])
    return "\n".join(parts)


def render_card(
    decision: PortfolioDecision,
    *,
    ticker: str,
    trade_date: str,
    run_id: str,
    provider: str,
    model_deep: str,
    model_quick: str,
    final_trade_decision_md: str,
    report_uri: str,
    tokens_total: Optional[int] = None,
    cost_usd: Optional[float] = None,
    duration_seconds: Optional[float] = None,
    generated_at: Optional[str] = None,
) -> dict:
    """Project a PortfolioDecision plus run metadata into the card.json shape.

    The card.json artifact is the structured projection consumed by the web
    frontend RecommendationCard component and (in Phase C) by the cloud
    DynamoDB store. The full decision markdown is preserved as
    ``final_trade_decision_md`` so the card is self-contained for clients
    that do not have direct access to the report bundle.

    ``generated_at`` defaults to the current UTC instant, ISO formatted.
    """
    if generated_at is None:
        generated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    card: dict = {
        "schema_version": CARD_SCHEMA_VERSION,
        "ticker": ticker,
        "trade_date": trade_date,
        "run_id": run_id,
        "rating": decision.rating.value,
        "executive_summary": decision.executive_summary,
        "investment_thesis": decision.investment_thesis,
        "price_target": decision.price_target,
        "time_horizon": decision.time_horizon,
        "position_action": decision.position_action.value if decision.position_action else None,
        "tranches": (
            [t.model_dump() for t in decision.tranches] if decision.tranches else None
        ),
        "stop_loss": decision.stop_loss.model_dump() if decision.stop_loss else None,
        "hedging": (
            [h.model_dump() for h in decision.hedging] if decision.hedging else None
        ),
        "catalysts": (
            [c.model_dump() for c in decision.catalysts] if decision.catalysts else None
        ),
        "risks": (
            [r.model_dump() for r in decision.risks] if decision.risks else None
        ),
        "price_levels": decision.price_levels.model_dump() if decision.price_levels else None,
        "portfolio_weight": (
            decision.portfolio_weight.model_dump() if decision.portfolio_weight else None
        ),
        "final_trade_decision_md": final_trade_decision_md,
        "report_uri": report_uri,
        "provider": provider,
        "model_deep": model_deep,
        "model_quick": model_quick,
        "tokens_total": tokens_total,
        "cost_usd": cost_usd,
        "duration_seconds": duration_seconds,
        "generated_at": generated_at,
    }
    return card


# ---------------------------------------------------------------------------
# Sentiment Analyst
# ---------------------------------------------------------------------------


class SentimentBand(str, Enum):
    """Discrete sentiment direction produced by the Sentiment Analyst.

    Six tiers keep the signal granular enough to be actionable while remaining
    small enough for every provider to map reliably from its JSON output.
    """

    BULLISH = "Bullish"
    MILDLY_BULLISH = "Mildly Bullish"
    NEUTRAL = "Neutral"
    MIXED = "Mixed"
    MILDLY_BEARISH = "Mildly Bearish"
    BEARISH = "Bearish"


class SentimentReport(BaseModel):
    """Structured sentiment report produced by the Sentiment Analyst.

    Replaces the previous free-form prose output so downstream consumers
    (dashboards, audit logs, PDF renderers, other agents) can read
    ``overall_band`` and ``overall_score`` without maintaining fragile regex
    fallbacks that drift with every model release. ``narrative`` preserves the
    rich source-by-source analysis; ``render_sentiment_report`` prepends a
    deterministic header so the saved report stays human-readable.
    """

    overall_band: SentimentBand = Field(
        description=(
            "Overall sentiment direction. Exactly one of: "
            "Bullish / Mildly Bullish / Neutral / Mixed / Mildly Bearish / Bearish. "
            "Use Mixed when sources point in clearly different directions. "
            "Use Neutral only when all sources are genuinely silent or non-committal."
        ),
    )
    overall_score: float = Field(
        ge=0.0,
        le=10.0,
        description=(
            "Numeric sentiment intensity on a 0–10 scale. "
            "0 = maximally bearish, 5 = neutral, 10 = maximally bullish. "
            "Guideline for consistency with overall_band: "
            "Bullish ~6.5–10, Mildly Bullish ~5.5–6.4, Neutral/Mixed ~4.5–5.5, "
            "Mildly Bearish ~3.5–4.4, Bearish ~0–3.4. "
            "Only the 0–10 bounds are enforced."
        ),
    )
    confidence: Literal["low", "medium", "high"] = Field(
        description=(
            "Confidence in the assessment based on data quality and sample size. "
            "Use 'low' when one or more sources returned a placeholder or fewer "
            "than 5 data points; 'medium' when data is present but sparse; "
            "'high' when all three sources returned substantive data."
        ),
    )
    narrative: str = Field(
        description=(
            "Full sentiment report covering, in order: "
            "(1) source-by-source breakdown with specific evidence (cite message "
            "counts, ratios, notable posts); "
            "(2) cross-source divergences and alignments; "
            "(3) dominant narrative themes; "
            "(4) catalysts and risks surfaced by the data; "
            "(5) a markdown table summarising key sentiment signals, their "
            "direction, source, and supporting evidence. "
            "Keep it informative and substantive: develop each section thoroughly "
            "with concrete evidence so every point adds new signal for the trader."
        ),
    )


def render_sentiment_report(report: SentimentReport) -> str:
    """Render a SentimentReport to the markdown shape the rest of the system expects.

    The structured header (band + score + confidence) is prepended to the
    narrative so the saved report is both human-readable and machine-parseable
    without regex.
    """
    return "\n".join([
        f"**Overall Sentiment:** **{report.overall_band.value}** "
        f"(Score: {report.overall_score:.1f}/10)",
        f"**Confidence:** {report.confidence.capitalize()}",
        "",
        report.narrative,
    ])
