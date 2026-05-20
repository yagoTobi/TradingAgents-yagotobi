"""TradingAgents CLI entry point: Typer app + analyze command."""

from typing import Optional

import typer
from dotenv import load_dotenv
from rich.console import Console

# Load environment variables before importing modules that read them
load_dotenv()
load_dotenv(".env.enterprise", override=False)

from cli.ledger import ledger_app
from cli.runner import run_analysis
from tradingagents.cycle.show import cycle_app
from tradingagents.default_config import DEFAULT_CONFIG

console = Console()

app = typer.Typer(
    name="TradingAgents",
    help="TradingAgents CLI: Multi-Agents LLM Financial Trading Framework",
    add_completion=True,
)


@app.command()
def analyze(
    ticker: Optional[str] = typer.Argument(
        None,
        help="Ticker to analyze (e.g. AAPL, SPY, 7203.T). Skips the ticker prompt when given.",
    ),
    checkpoint: bool = typer.Option(
        False,
        "--checkpoint",
        help="Enable checkpoint/resume: save state after each node so a crashed run can resume.",
    ),
    clear_checkpoints: bool = typer.Option(
        False,
        "--clear-checkpoints",
        help="Delete all saved checkpoints before running (force fresh start).",
    ),
    use_defaults: bool = typer.Option(
        False,
        "--default",
        help="Skip every prompt; use DEFAULT_CONFIG['default_*'] (override via TRADINGAGENTS_DEFAULT_* env vars).",
    ),
):
    if clear_checkpoints:
        from tradingagents.graph.checkpointer import clear_all_checkpoints

        n = clear_all_checkpoints(DEFAULT_CONFIG["data_cache_dir"])
        console.print(f"[yellow]Cleared {n} checkpoint(s).[/yellow]")
    run_analysis(checkpoint=checkpoint, preset_ticker=ticker, use_defaults=use_defaults)


app.add_typer(ledger_app, name="ledger")
app.add_typer(cycle_app, name="cycle")


if __name__ == "__main__":
    app()
