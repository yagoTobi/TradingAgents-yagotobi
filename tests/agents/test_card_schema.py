"""Card schema acceptance + render_pm_decision regression coverage.

Covers the Phase A card.json contract:

- ``PortfolioDecision`` accepts realistic EN and ES bodies, with and without
  tranche structures, matching what we have in ``reports/`` from real runs.
- ``render_pm_decision`` keeps the canonical ``**Rating**`` /
  ``**Executive Summary**`` / ``**Investment Thesis**`` shape that the memory
  log, signal processor, and saved markdown all parse — and stays a no-op for
  card-only fields (tranches, catalysts, risks, etc.).
- ``render_card`` projects the structured fields plus run metadata into the
  exact dict shape the web frontend ``RecommendationCard`` consumes.
"""

from __future__ import annotations

import pytest

from tradingagents.agents.schemas import (
    CARD_SCHEMA_VERSION,
    Catalyst,
    HedgeLeg,
    PortfolioDecision,
    PortfolioRating,
    PortfolioWeight,
    PositionAction,
    PriceLevels,
    Risk,
    StopLoss,
    Tranche,
    render_card,
    render_pm_decision,
)

# ---------------------------------------------------------------------------
# Fixtures derived from real runs in reports/
# ---------------------------------------------------------------------------


META_EXEC = (
    "Initiate an Overweight position in META via a disciplined three-tranche "
    "scale-in, with Tranche 1 sized at 30% of intended position at ~$632, a "
    "hard trade stop at $600, and a thesis-invalidation level at a weekly "
    "close below $585."
)
META_THESIS = (
    "Bull case anchored in already-realized fundamentals: $26.77B quarterly "
    "net income, 33% revenue growth, 40.6% operating margins, 16.6x forward "
    "P/E, PEG 0.91. Technical 'death zone' below declining 200-day SMA at "
    "$665 warrants scaling rather than full Buy."
)


AMZN_EXEC_ES = (
    "Asignar calificación Overweight a AMZN con horizonte 12-24 meses. "
    "Iniciar Tranche 1 al 25% del objetivo total con stop activo en $262 y "
    "stop estructural en $228."
)
AMZN_THESIS_ES = (
    "Tesis estructural sólida: backlog AI/AWS de $225B, FCO creciendo 53% "
    "interanual a $26B, márgenes operativos AWS sostenidos por encima del "
    "30%, Golden Cross confirmado con VWMA ascendente en $264.72."
)


@pytest.fixture
def meta_decision_full() -> PortfolioDecision:
    """EN — Overweight with full tranches/catalysts/risks/hedging."""
    return PortfolioDecision(
        rating=PortfolioRating.OVERWEIGHT,
        executive_summary=META_EXEC,
        investment_thesis=META_THESIS,
        price_target=691.0,
        time_horizon="6-12 months",
        position_action=PositionAction.INITIATE,
        tranches=[
            Tranche(tranche_n=1, size_pct=30, price_zone_low=632, price_zone_high=632, trigger="at market"),
            Tranche(tranche_n=2, size_pct=35, price_zone_low=650, price_zone_high=665, trigger="200-day MA reclaim"),
            Tranche(tranche_n=3, size_pct=35, price_zone_low=665, price_zone_high=None, trigger="Clean 200-day breakout"),
        ],
        stop_loss=StopLoss(kind="mechanical", level=600.0, anchor="1.5x ATR"),
        hedging=[HedgeLeg(instrument="put", tenor_months=3, otm_pct=8, notional_pct=100)],
        catalysts=[
            Catalyst(label="Broadcom earnings", date="2026-06-03", kind="proof_point"),
            Catalyst(label="META Q2 print", date="next month", kind="earnings"),
        ],
        risks=[
            Risk(label="CapEx 46.8% YoY compressing FCF", severity="medium"),
            Risk(label="Below declining 200-day MA", severity="high"),
            Risk(label="Buybacks suspended; net debt +$35B", severity="medium"),
        ],
        price_levels=PriceLevels(
            current=632.0,
            entry=632.0,
            target=691.0,
            hard_stop=600.0,
            thesis_break=585.0,
            ma_200=665.0,
            prior_peak=743.0,
        ),
        portfolio_weight=PortfolioWeight(min_pct=2.0, max_pct=4.0, unit="pct_nav"),
    )


@pytest.fixture
def amzn_decision_es_minimal() -> PortfolioDecision:
    """ES — Overweight with no tranches/catalysts (card-only fields all null)."""
    return PortfolioDecision(
        rating=PortfolioRating.OVERWEIGHT,
        executive_summary=AMZN_EXEC_ES,
        investment_thesis=AMZN_THESIS_ES,
        price_target=320.0,
        time_horizon="12-24 meses",
    )


# ---------------------------------------------------------------------------
# Schema acceptance — EN + ES bodies, with / without tranches
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestPortfolioDecisionSchema:
    def test_accepts_full_en_decision_with_tranches(self, meta_decision_full):
        assert meta_decision_full.rating == PortfolioRating.OVERWEIGHT
        assert meta_decision_full.position_action == PositionAction.INITIATE
        assert len(meta_decision_full.tranches) == 3
        assert sum(t.size_pct for t in meta_decision_full.tranches) == 100
        assert meta_decision_full.tranches[0].price_zone_low == 632

    def test_accepts_minimal_es_decision_no_tranches(self, amzn_decision_es_minimal):
        # ES body must be accepted as-is; card-only fields default to None.
        assert amzn_decision_es_minimal.rating == PortfolioRating.OVERWEIGHT
        assert amzn_decision_es_minimal.tranches is None
        assert amzn_decision_es_minimal.catalysts is None
        assert amzn_decision_es_minimal.risks is None
        assert amzn_decision_es_minimal.stop_loss is None
        assert amzn_decision_es_minimal.position_action is None
        assert "Overweight" in amzn_decision_es_minimal.executive_summary or "12-24" in amzn_decision_es_minimal.time_horizon

    def test_round_trip_through_model_dump(self, meta_decision_full):
        # The web worker / CLI path validates a dict back to the model — so
        # model_dump → model_validate must round-trip without data loss.
        dumped = meta_decision_full.model_dump()
        restored = PortfolioDecision.model_validate(dumped)
        assert restored == meta_decision_full

    def test_all_5_tier_ratings_accepted(self):
        for rating in PortfolioRating:
            d = PortfolioDecision(
                rating=rating,
                executive_summary="x",
                investment_thesis="y",
            )
            assert d.rating == rating

    def test_all_position_actions_accepted(self):
        for action in PositionAction:
            d = PortfolioDecision(
                rating=PortfolioRating.HOLD,
                executive_summary="x",
                investment_thesis="y",
                position_action=action,
            )
            assert d.position_action == action


# ---------------------------------------------------------------------------
# render_pm_decision — markdown shape regression
# ---------------------------------------------------------------------------


@pytest.mark.unit
class TestRenderPmDecisionMarkdown:
    def test_card_only_fields_do_not_leak_into_markdown(self, meta_decision_full):
        """Tranches, catalysts, risks, hedging, etc. are card-only — they must
        not appear in the rendered markdown that downstream parsers consume.
        """
        md = render_pm_decision(meta_decision_full)
        assert "**Rating**: Overweight" in md
        assert "**Executive Summary**:" in md
        assert "**Investment Thesis**:" in md
        assert "**Price Target**: 691.0" in md
        assert "**Time Horizon**: 6-12 months" in md
        # Card-only section headers must be absent — guard against future
        # render code accidentally adding ``**Tranches**:`` / ``**Catalysts**:``
        # etc. (Body prose can mention tranches, that's fine.)
        for header in ("**Tranches**", "**Catalysts**", "**Risks**", "**Hedging**", "**Stop Loss**", "**Position Action**", "**Portfolio Weight**", "**Price Levels**"):
            assert header not in md, f"{header!r} leaked into PM markdown"

    def test_es_body_renders_unchanged(self, amzn_decision_es_minimal):
        md = render_pm_decision(amzn_decision_es_minimal)
        assert "**Rating**: Overweight" in md
        assert "12-24 meses" in md
        # ES body preserved verbatim in the executive summary.
        assert "Iniciar Tranche 1 al 25%" in md
        # No card-only section header injected.
        assert "**Tranches**" not in md

    def test_optional_fields_omitted_when_absent(self):
        d = PortfolioDecision(
            rating=PortfolioRating.HOLD,
            executive_summary="x",
            investment_thesis="y",
        )
        md = render_pm_decision(d)
        assert "Price Target" not in md
        assert "Time Horizon" not in md


# ---------------------------------------------------------------------------
# render_card — frontend contract
# ---------------------------------------------------------------------------


def _baseline_card(decision: PortfolioDecision, **overrides):
    kwargs = dict(  # noqa: C408  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
        ticker="META",
        trade_date="2026-06-01",
        run_id="META_2026-06-01_1717280000",
        provider="bedrock",
        model_deep="global.anthropic.claude-opus-4-7",
        model_quick="global.anthropic.claude-sonnet-4-6",
        final_trade_decision_md=render_pm_decision(decision),
        report_uri="/tmp/reports/META_20260601_210326",
        tokens_total=120_000,
        cost_usd=1.42,
        duration_seconds=612.5,
        generated_at="2026-06-01T21:03:26+00:00",
    )
    kwargs.update(overrides)
    return render_card(decision, **kwargs)


@pytest.mark.unit
class TestRenderCard:
    def test_full_card_shape(self, meta_decision_full):
        card = _baseline_card(meta_decision_full)
        assert card["schema_version"] == CARD_SCHEMA_VERSION
        assert card["ticker"] == "META"
        assert card["rating"] == "Overweight"
        assert card["position_action"] == "initiate"
        assert card["price_target"] == 691.0
        assert card["time_horizon"] == "6-12 months"
        # Nested structures are projected as plain dicts/lists for JSON dump.
        assert isinstance(card["tranches"], list) and len(card["tranches"]) == 3
        assert card["tranches"][0]["tranche_n"] == 1
        assert isinstance(card["stop_loss"], dict)
        assert card["stop_loss"]["level"] == 600.0
        assert isinstance(card["price_levels"], dict)
        assert card["price_levels"]["target"] == 691.0
        assert isinstance(card["hedging"], list) and card["hedging"][0]["instrument"] == "put"
        assert isinstance(card["catalysts"], list) and card["catalysts"][0]["label"] == "Broadcom earnings"
        assert isinstance(card["risks"], list) and len(card["risks"]) == 3
        assert isinstance(card["portfolio_weight"], dict)
        assert card["portfolio_weight"]["unit"] == "pct_nav"
        # Run metadata + final markdown round-trip.
        assert card["provider"] == "bedrock"
        assert card["model_deep"] == "global.anthropic.claude-opus-4-7"
        assert "**Rating**: Overweight" in card["final_trade_decision_md"]
        assert card["tokens_total"] == 120_000
        assert card["cost_usd"] == 1.42
        assert card["duration_seconds"] == 612.5
        assert card["generated_at"] == "2026-06-01T21:03:26+00:00"

    def test_minimal_card_nullables(self, amzn_decision_es_minimal):
        card = _baseline_card(amzn_decision_es_minimal, ticker="AMZN", trade_date="2026-05-11")
        assert card["ticker"] == "AMZN"
        assert card["rating"] == "Overweight"
        # Card-only fields all serialize to None when absent.
        for k in ("position_action", "tranches", "stop_loss", "hedging", "catalysts", "risks", "price_levels", "portfolio_weight"):
            assert card[k] is None, f"{k} should be None for minimal decision"
        assert card["price_target"] == 320.0
        assert card["time_horizon"] == "12-24 meses"

    def test_generated_at_defaults_to_utc_iso(self, meta_decision_full):
        # Omitting generated_at must produce a non-empty ISO string.
        card = render_card(
            meta_decision_full,
            ticker="META",
            trade_date="2026-06-01",
            run_id="x",
            provider="bedrock",
            model_deep="d",
            model_quick="q",
            final_trade_decision_md="md",
            report_uri="u",
        )
        assert isinstance(card["generated_at"], str) and len(card["generated_at"]) >= 19

    def test_schema_version_is_v1(self, meta_decision_full):
        card = _baseline_card(meta_decision_full)
        assert card["schema_version"] == "v1"
