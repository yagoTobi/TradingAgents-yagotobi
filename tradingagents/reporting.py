"""Declarative report traversal shared by CLI and programmatic runs."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path


@dataclass(frozen=True)
class ReportItemSpec:
    """One markdown artifact within a report group."""

    key: str
    title: str
    filename: str


@dataclass(frozen=True)
class ReportGroupSpec:
    """One ordered report group and its source mapping."""

    heading: str
    directory: str
    source_key: str | None
    border_style: str
    items: tuple[ReportItemSpec, ...]


REPORT_GROUPS = (
    ReportGroupSpec(
        heading="I. Analyst Team Reports",
        directory="1_analysts",
        source_key=None,
        border_style="cyan",
        items=(
            ReportItemSpec("market_report", "Market Analyst", "market.md"),
            ReportItemSpec("sentiment_report", "Social Analyst", "sentiment.md"),
            ReportItemSpec("news_report", "News Analyst", "news.md"),
            ReportItemSpec(
                "fundamentals_report",
                "Fundamentals Analyst",
                "fundamentals.md",
            ),
        ),
    ),
    ReportGroupSpec(
        heading="II. Research Team Decision",
        directory="2_research",
        source_key="investment_debate_state",
        border_style="magenta",
        items=(
            ReportItemSpec("bull_history", "Bull Researcher", "bull.md"),
            ReportItemSpec("bear_history", "Bear Researcher", "bear.md"),
            ReportItemSpec("judge_decision", "Research Manager", "manager.md"),
        ),
    ),
    ReportGroupSpec(
        heading="III. Trading Team Plan",
        directory="3_trading",
        source_key=None,
        border_style="yellow",
        items=(
            ReportItemSpec(
                "trader_investment_plan",
                "Trader",
                "trader.md",
            ),
        ),
    ),
    ReportGroupSpec(
        heading="IV. Risk Management Team Decision",
        directory="4_risk",
        source_key="risk_debate_state",
        border_style="red",
        items=(
            ReportItemSpec(
                "aggressive_history",
                "Aggressive Analyst",
                "aggressive.md",
            ),
            ReportItemSpec(
                "conservative_history",
                "Conservative Analyst",
                "conservative.md",
            ),
            ReportItemSpec("neutral_history", "Neutral Analyst", "neutral.md"),
        ),
    ),
    ReportGroupSpec(
        heading="V. Portfolio Manager Decision",
        directory="5_portfolio",
        source_key="risk_debate_state",
        border_style="green",
        items=(
            ReportItemSpec(
                "judge_decision",
                "Portfolio Manager",
                "decision.md",
            ),
        ),
    ),
)


def iter_report_groups(
    final_state: dict,
) -> Iterator[tuple[ReportGroupSpec, tuple[tuple[ReportItemSpec, str], ...]]]:
    """Yield non-empty report groups in display and filesystem order."""
    for group in REPORT_GROUPS:
        source = (
            final_state
            if group.source_key is None
            else final_state.get(group.source_key) or {}
        )
        entries = tuple(
            (item, source[item.key])
            for item in group.items
            if source.get(item.key)
        )
        if entries:
            yield group, entries


def write_report_tree(final_state: dict, ticker: str, save_path) -> Path:
    """Save a completed run's reports to ``save_path``; return the complete-report path."""
    save_path = Path(save_path)
    save_path.mkdir(parents=True, exist_ok=True)
    sections = []

    for group, entries in iter_report_groups(final_state):
        group_dir = save_path / group.directory
        group_dir.mkdir(exist_ok=True)
        for item, content in entries:
            (group_dir / item.filename).write_text(content, encoding="utf-8")
        rendered = "\n\n".join(
            f"### {item.title}\n{content}" for item, content in entries
        )
        sections.append(f"## {group.heading}\n\n{rendered}")

    header = (
        f"# Trading Analysis Report: {ticker}\n\n"
        f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n"
    )
    complete_report = save_path / "complete_report.md"
    complete_report.write_text(
        header + "\n\n".join(sections),
        encoding="utf-8",
    )
    return complete_report
