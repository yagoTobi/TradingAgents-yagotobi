"""`tradingagents cycle show` — render a CycleContext for inspection.

Mirrors cli/ledger.py:show_summary look-and-feel (D-12 reinterpreted —
same Rich Table/Panel objects, same theme, but built directly here rather
than imported from cli/display.py; see RESEARCH Pitfall 5 — cli/display.py
is the live-view TUI layout, not summary helpers, and the Decision Surface
block at the bottom of plan 02-03's PLAN.md).

Exit codes (D-14, ERRH-05):
  0 — reconciled=True
  1 — reconciled=False
  2 — environment failure (missing ledger.db, unresolvable account, bad date)
"""
from __future__ import annotations

import datetime
import json
import logging
from pathlib import Path

import typer
from rich import box
from rich.table import Table

from cli.utils import _fmt_eur, _fmt_qty, _resolve_account, console
from tradingagents.cycle import build_cycle_context
from tradingagents.storage.ledger_store import _default_db_path

logger = logging.getLogger(__name__)

cycle_app = typer.Typer(
    name="cycle",
    help="Inspect a CycleContext for any date.",
    no_args_is_help=True,
)


def _parse_date(date: str | None) -> str | None:
    """Parse user-supplied --date strictly via fromisoformat (T-02-02 mitigation).

    Returns None when caller passed nothing (factory will default via BDay rollback).
    Raises typer.Exit(2) with clean error on invalid format — no traceback leaks.
    """
    if date is None:
        return None
    try:
        datetime.date.fromisoformat(date)  # strict YYYY-MM-DD validation
    except ValueError:
        console.print(
            f"[red]error: invalid --date '{date}'. "
            "Expected YYYY-MM-DD (e.g. 2026-05-15).[/red]"
        )
        raise typer.Exit(code=2)  # noqa: B904  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
    return date  # D-11: passthrough literal — no walkback


def _check_db_exists() -> None:
    """Verify ledger.db exists; clean error + Exit(2) if not (T-02-04 mitigation)."""
    db_path = _default_db_path()
    if not Path(db_path).exists():
        console.print(
            f"[red]error: ledger database not found at {db_path}. "
            "Run `tradingagents ledger pull` first.[/red]"
        )
        raise typer.Exit(code=2)


@cycle_app.command("show")
def show(
    date: str | None = typer.Option(
        None, "--date", "-d",
        help="ISO date YYYY-MM-DD; default: most recent business day",
    ),
    account: str | None = typer.Option(
        None, "--account", "-a",
        help="IBKR account id; default: env or DB inference",
    ),
    as_json: bool = typer.Option(
        False, "--json",
        help="Emit compact JSON for piping (D-13 schema)",
    ),
) -> None:
    """Render a CycleContext: reconciliation flag, positions, NAV, price coverage."""
    _check_db_exists()
    as_of_date = _parse_date(date)
    account_id = _resolve_account(account)

    ctx = build_cycle_context(as_of_date=as_of_date, account_id=account_id)

    # Pre-fetch prices for all eligible positions so coverage stats are populated
    # by the time we render the table or JSON. Only STK + ETF reach the network
    # via PriceCache._ALLOWED — no user-supplied symbols (T-02-03 mitigation).
    for pos in ctx.portfolio.positions:
        ctx.prices.get(pos["symbol"], pos["asset_class"])

    eligible_symbols = [
        p["symbol"] for p in ctx.portfolio.positions
        if p.get("asset_class") in {"STK", "ETF"}
    ]
    coverage = ctx.prices.coverage_pct(eligible_symbols)
    missing = ctx.prices.missing_symbols()
    nav_eur = ctx.portfolio.nav_eur(ctx.prices)

    if as_json:
        payload = {
            "as_of_date": ctx.portfolio.as_of_date,
            "reconciled": ctx.reconciled,
            "position_count": len(ctx.portfolio.positions),
            "nav_eur": round(nav_eur, 2),
            "price_coverage_pct": round(coverage, 2),
            "missing_prices": missing,
        }
        console.print_json(json.dumps(payload))
        raise typer.Exit(code=0 if ctx.reconciled else 1)

    # Default Rich rendering — mirrors cli/ledger.py:show_summary header grid.
    recon_color = "green" if ctx.reconciled else "red"
    recon_text = "True" if ctx.reconciled else "False"
    header = Table.grid(padding=(0, 2))
    header.add_column(style="dim")
    header.add_column(style="bold")
    header.add_row("As of", ctx.portfolio.as_of_date)
    header.add_row("Account", ctx.portfolio.account_id)
    header.add_row("Reconciled", f"[{recon_color}]{recon_text}[/{recon_color}]")
    header.add_row("Positions", str(len(ctx.portfolio.positions)))
    header.add_row("NAV (EUR, cost basis)", _fmt_eur(nav_eur))
    header.add_row(
        "Price coverage",
        f"{coverage:.1f}% ({len(missing)} missing)",
    )
    console.print(header)
    console.print()

    if ctx.portfolio.positions:
        tbl = Table(
            title="Positions",
            box=box.SIMPLE_HEAD,
            header_style="bold cyan",
        )
        tbl.add_column("Symbol")
        tbl.add_column("Class")
        tbl.add_column("Qty", justify="right")
        tbl.add_column("Cost Basis (EUR)", justify="right")
        tbl.add_column("Market Price", justify="right")
        for p in ctx.portfolio.positions:
            # Cached — no re-fetch (CYCL-04 memoization)
            price = ctx.prices.get(p["symbol"], p["asset_class"])
            price_cell = (
                f"{price:,.2f}" if price is not None else "[red]missing[/red]"
            )
            tbl.add_row(
                p["symbol"],
                p["asset_class"],
                _fmt_qty(p["quantity"]),
                _fmt_eur(p.get("total_cost_basis_base")),
                price_cell,
            )
        console.print(tbl)
    else:
        console.print("[yellow]No positions for this date.[/yellow]")

    if missing:
        console.print()
        console.print(f"[yellow]Missing prices: {', '.join(missing)}[/yellow]")

    # ERRH-05 / D-14: exit code drives shell scripting
    raise typer.Exit(code=0 if ctx.reconciled else 1)
