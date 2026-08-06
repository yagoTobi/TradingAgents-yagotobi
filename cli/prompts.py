"""Interactive CLI prompts: ticker, date, analysts, provider, etc."""

from __future__ import annotations

import datetime
from pathlib import Path

import typer
from rich.align import Align
from rich.console import Console
from rich.panel import Panel

from cli.announcements import display_announcements, fetch_announcements
from cli.models import AnalystType
from cli.utils import (
    ask_anthropic_effort,
    ask_gemini_thinking_config,
    ask_openai_reasoning_effort,
    ask_output_language,
    select_analysts,
    select_deep_thinking_agent,
    select_llm_provider,
    select_research_depth,
    select_shallow_thinking_agent,
)
from tradingagents.default_config import DEFAULT_CONFIG

console = Console()


def get_ticker():
    """Prompt for the ticker symbol, defaulting to ``SPY``."""
    return typer.prompt("", default="SPY")


def get_analysis_date():
    """Prompt for the analysis date (YYYY-MM-DD), re-asking until it is valid and not in the future."""
    while True:
        date_str = typer.prompt(
            "", default=datetime.datetime.now().strftime("%Y-%m-%d")
        )
        try:
            analysis_date = datetime.datetime.strptime(date_str, "%Y-%m-%d")
            if analysis_date.date() > datetime.datetime.now().date():
                console.print("[red]Error: Analysis date cannot be in the future[/red]")
                continue
            return date_str
        except ValueError:
            console.print(
                "[red]Error: Invalid date format. Please use YYYY-MM-DD[/red]"
            )


def _question_box(title, prompt, default=None):
    body = f"[bold]{title}[/bold]\n[dim]{prompt}[/dim]"
    if default:
        body += f"\n[dim]Default: {default}[/dim]"
    return Panel(body, border_style="blue", padding=(1, 2))


def get_user_selections(
    preset_ticker: str | None = None,
    use_defaults: bool = False,
):
    """Drive all interactive prompts and return the selection dict.

    When ``use_defaults`` is set, every prompt with a sensible default is
    skipped: today's date, all four analysts, and ``DEFAULT_CONFIG['default_*']``
    (research depth, output language, LLM provider, deep/quick thinkers).
    Override per-user via ``TRADINGAGENTS_DEFAULT_*`` env vars.
    """
    welcome_path = Path(__file__).parent / "static" / "welcome.txt"
    welcome_ascii = welcome_path.read_text(encoding="utf-8")

    welcome_content = (
        f"{welcome_ascii}\n"
        "[bold green]TradingAgents: Multi-Agents LLM Financial Trading Framework - CLI[/bold green]\n\n"
        "[bold]Workflow Steps:[/bold]\n"
        "I. Analyst Team → II. Research Team → III. Trader → IV. Risk Management → V. Portfolio Management\n\n"
        "[dim]Built by [Tauric Research](https://github.com/TauricResearch)[/dim]"
    )
    welcome_box = Panel(
        welcome_content,
        border_style="green",
        padding=(1, 2),
        title="Welcome to TradingAgents",
        subtitle="Multi-Agents LLM Financial Trading Framework",
    )
    console.print(Align.center(welcome_box))
    console.print()
    console.print()

    display_announcements(console, fetch_announcements())

    # Step 1: Ticker
    if preset_ticker:
        selected_ticker = preset_ticker.upper()
        console.print(f"[green]Ticker:[/green] {selected_ticker} [dim](from CLI argument)[/dim]")
    else:
        console.print(
            _question_box(
                "Step 1: Ticker Symbol",
                "Enter the exact ticker symbol to analyze, including exchange suffix when needed (examples: SPY, CNC.TO, 7203.T, 0700.HK)",
                "SPY",
            )
        )
        selected_ticker = get_ticker()

    # Step 2: Date
    default_date = datetime.datetime.now().strftime("%Y-%m-%d")
    if use_defaults:
        analysis_date = default_date
        console.print(f"[green]Analysis date:[/green] {analysis_date} [dim](--default)[/dim]")
    else:
        console.print(
            _question_box("Step 2: Analysis Date", "Enter the analysis date (YYYY-MM-DD)", default_date)
        )
        analysis_date = get_analysis_date()

    # Step 3: Output language
    if use_defaults:
        output_language = DEFAULT_CONFIG["default_output_language"]
        console.print(f"[green]Output language:[/green] {output_language} [dim](--default)[/dim]")
    else:
        console.print(
            _question_box("Step 3: Output Language", "Select the language for analyst reports and final decision")
        )
        output_language = ask_output_language()

    # Step 4: Analysts
    if use_defaults:
        selected_analysts = [
            AnalystType.MARKET,
            AnalystType.SOCIAL,
            AnalystType.NEWS,
            AnalystType.FUNDAMENTALS,
        ]
        console.print(
            f"[green]Selected analysts:[/green] {', '.join(a.value for a in selected_analysts)} [dim](--default: all)[/dim]"
        )
    else:
        console.print(
            _question_box("Step 4: Analysts Team", "Select your LLM analyst agents for the analysis")
        )
        selected_analysts = select_analysts()
        console.print(
            f"[green]Selected analysts:[/green] {', '.join(a.value for a in selected_analysts)}"
        )

    # Step 5: Research depth
    if use_defaults:
        selected_research_depth = DEFAULT_CONFIG["default_research_depth"]
        console.print(f"[green]Research depth:[/green] {selected_research_depth} [dim](--default)[/dim]")
    else:
        console.print(_question_box("Step 5: Research Depth", "Select your research depth level"))
        selected_research_depth = select_research_depth()

    # Step 6: LLM provider
    if use_defaults:
        selected_llm_provider = DEFAULT_CONFIG["default_llm_provider"]
        backend_url = DEFAULT_CONFIG["default_backend_url"]
        console.print(f"[green]LLM provider:[/green] {selected_llm_provider} [dim](--default)[/dim]")
    else:
        console.print(_question_box("Step 6: LLM Provider", "Select your LLM provider"))
        selected_llm_provider, backend_url = select_llm_provider()

    # Step 7: Thinking agents
    if use_defaults:
        selected_shallow_thinker = DEFAULT_CONFIG["default_quick_think_llm"]
        selected_deep_thinker = DEFAULT_CONFIG["default_deep_think_llm"]
        console.print(
            f"[green]Thinking agents:[/green] quick={selected_shallow_thinker} · deep={selected_deep_thinker} [dim](--default)[/dim]"
        )
    else:
        console.print(_question_box("Step 7: Thinking Agents", "Select your thinking agents for analysis"))
        selected_shallow_thinker = select_shallow_thinking_agent(selected_llm_provider)
        selected_deep_thinker = select_deep_thinking_agent(selected_llm_provider)

    # Step 8: Provider-specific
    thinking_level = None
    reasoning_effort = None
    anthropic_effort = None

    provider_lower = selected_llm_provider.lower()
    if use_defaults:
        pass
    elif provider_lower == "google":
        console.print(_question_box("Step 8: Thinking Mode", "Configure Gemini thinking mode"))
        thinking_level = ask_gemini_thinking_config()
    elif provider_lower == "openai":
        console.print(_question_box("Step 8: Reasoning Effort", "Configure OpenAI reasoning effort level"))
        reasoning_effort = ask_openai_reasoning_effort()
    elif provider_lower == "anthropic":
        console.print(_question_box("Step 8: Effort Level", "Configure Claude effort level"))
        anthropic_effort = ask_anthropic_effort()

    return {
        "ticker": selected_ticker,
        "analysis_date": analysis_date,
        "analysts": selected_analysts,
        "research_depth": selected_research_depth,
        "llm_provider": selected_llm_provider.lower(),
        "backend_url": backend_url,
        "shallow_thinker": selected_shallow_thinker,
        "deep_thinker": selected_deep_thinker,
        "google_thinking_level": thinking_level,
        "openai_reasoning_effort": reasoning_effort,
        "anthropic_effort": anthropic_effort,
        "output_language": output_language,
    }
