"""Persist final analysis state to disk and render the complete report on screen."""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError
from rich.console import Console
from rich.markdown import Markdown
from rich.panel import Panel
from rich.rule import Rule

from tradingagents.agents.schemas import PortfolioDecision, render_card
from tradingagents.reporting import iter_report_groups, write_report_tree

console = Console()


def _write_card_json(
    final_state,
    ticker: str,
    portfolio_dir: Path,
    *,
    run_meta: dict | None = None,
) -> Path | None:
    """Project the structured PortfolioDecision into card.json next to decision.md.

    No-op when the PM ran in free-text fallback mode (``portfolio_decision``
    absent from state) — there is no structured artifact to project.
    """
    raw = final_state.get("portfolio_decision")
    if not raw:
        return None
    try:
        decision = PortfolioDecision.model_validate(raw)
    except ValidationError:
        return None

    run_meta = run_meta or {}
    card = render_card(
        decision,
        ticker=ticker,
        trade_date=str(final_state.get("trade_date") or run_meta.get("trade_date") or ""),
        run_id=str(run_meta.get("run_id") or ""),
        provider=str(run_meta.get("llm_provider") or run_meta.get("provider") or ""),
        model_deep=str(run_meta.get("deep_think_llm") or run_meta.get("model_deep") or ""),
        model_quick=str(run_meta.get("quick_think_llm") or run_meta.get("model_quick") or ""),
        final_trade_decision_md=final_state.get("final_trade_decision") or "",
        report_uri=str(portfolio_dir.parent.resolve()),
        tokens_total=run_meta.get("tokens_total"),
        cost_usd=run_meta.get("cost_usd"),
        duration_seconds=run_meta.get("duration_seconds"),
    )
    card_path = portfolio_dir / "card.json"
    card_path.write_text(json.dumps(card, indent=2, ensure_ascii=False), encoding="utf-8")
    return card_path


def save_report_to_disk(final_state, ticker: str, save_path: Path, *, run_meta: dict | None = None):
    """Save complete analysis report to disk with organized subfolders."""
    complete_report = write_report_tree(final_state, ticker, save_path)
    portfolio_dir = save_path / "5_portfolio"
    if (portfolio_dir / "decision.md").exists():
        _write_card_json(final_state, ticker, portfolio_dir, run_meta=run_meta)
    return complete_report


def display_complete_report(final_state):
    """Display the complete analysis report sequentially (avoids truncation)."""
    console.print()
    console.print(Rule("Complete Analysis Report", style="bold green"))

    for group, entries in iter_report_groups(final_state):
        console.print(
            Panel(
                f"[bold]{group.heading}[/bold]",
                border_style=group.border_style,
            )
        )
        for item, content in entries:
            console.print(
                Panel(
                    Markdown(content),
                    title=item.title,
                    border_style="blue",
                    padding=(1, 2),
                )
            )
