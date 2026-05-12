"""Ledger CLI — read viewer + write operations (pull/snapshot/reconcile/refresh).

Read commands query ``ledger.db`` directly. Write commands delegate to the
existing ``ledger_pull``/``ledger_snapshot``/``ledger_reconcile`` module
``main()`` entrypoints so behavior stays identical to ``python -m``.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Optional

import typer
from rich.console import Console
from rich.table import Table
from rich import box

from tradingagents.storage.ledger_store import open_db
from tradingagents.storage import ledger_pull as _ledger_pull_mod
from tradingagents.storage import ledger_snapshot as _ledger_snapshot_mod
from tradingagents.storage import ledger_reconcile as _ledger_reconcile_mod

console = Console()

ledger_app = typer.Typer(
    name="ledger",
    help="Manage the local IBKR ledger: pull, snapshot, reconcile, refresh, show.",
    no_args_is_help=True,
)

show_app = typer.Typer(
    name="show",
    help="Print ledger contents to the console.",
    no_args_is_help=True,
)
ledger_app.add_typer(show_app, name="show")


def _fmt_eur(amount: Optional[float]) -> str:
    if amount is None:
        return "-"
    return f"€{amount:,.2f}"


def _fmt_qty(qty: float) -> str:
    if qty == int(qty):
        return f"{int(qty):,}"
    return f"{qty:,.4f}"


def _latest_snapshot_date(conn: sqlite3.Connection, account_id: Optional[str]) -> Optional[str]:
    if account_id:
        row = conn.execute(
            "SELECT MAX(as_of_date) FROM positions_snapshot WHERE account_id = ?",
            (account_id,),
        ).fetchone()
    else:
        row = conn.execute("SELECT MAX(as_of_date) FROM positions_snapshot").fetchone()
    return row[0] if row and row[0] else None


@show_app.command("positions")
def show_positions(
    date: Optional[str] = typer.Option(
        None, "--date", "-d", help="Snapshot date YYYY-MM-DD. Default: latest."
    ),
    account: Optional[str] = typer.Option(
        None, "--account", "-a", help="Account id filter (e.g. U12126276)."
    ),
    top: int = typer.Option(0, "--top", "-n", help="Top N by cost basis. 0 = all."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON instead of table."),
) -> None:
    """Show open positions from the latest (or given) snapshot."""
    with open_db() as conn:
        as_of = date or _latest_snapshot_date(conn, account)
        if not as_of:
            console.print("[yellow]No positions_snapshot rows found.[/yellow]")
            raise typer.Exit(code=1)

        params: list = [as_of]
        sql = (
            "SELECT as_of_date, account_id, symbol, asset_class, currency, "
            "quantity, avg_cost_native, avg_cost_base, total_cost_basis_base, "
            "realized_pnl_ytd_base "
            "FROM positions_snapshot WHERE as_of_date = ?"
        )
        if account:
            sql += " AND account_id = ?"
            params.append(account)
        sql += " ORDER BY total_cost_basis_base DESC"
        if top > 0:
            sql += f" LIMIT {top}"
        rows = conn.execute(sql, params).fetchall()

    if not rows:
        console.print(f"[yellow]No positions for {as_of}.[/yellow]")
        raise typer.Exit(code=1)

    total_cost = sum(r["total_cost_basis_base"] for r in rows)

    if as_json:
        console.print_json(
            json.dumps(
                {
                    "as_of_date": as_of,
                    "total_cost_basis_base_eur": round(total_cost, 2),
                    "position_count": len(rows),
                    "positions": [dict(r) for r in rows],
                }
            )
        )
        return

    table = Table(
        title=f"Positions @ {as_of}  ·  {len(rows)} rows  ·  cost basis {_fmt_eur(total_cost)}",
        box=box.SIMPLE_HEAD,
        header_style="bold cyan",
    )
    table.add_column("Symbol", style="bold")
    table.add_column("Class")
    table.add_column("CCY")
    table.add_column("Qty", justify="right")
    table.add_column("Avg Cost (native)", justify="right")
    table.add_column("Avg Cost (EUR)", justify="right")
    table.add_column("Cost Basis (EUR)", justify="right")
    table.add_column("% Book", justify="right")
    table.add_column("YTD P/L (EUR)", justify="right")

    for r in rows:
        pct = (r["total_cost_basis_base"] / total_cost * 100) if total_cost else 0.0
        pnl = r["realized_pnl_ytd_base"]
        pnl_str = f"[green]{_fmt_eur(pnl)}[/green]" if pnl > 0 else (
            f"[red]{_fmt_eur(pnl)}[/red]" if pnl < 0 else _fmt_eur(pnl)
        )
        table.add_row(
            r["symbol"],
            r["asset_class"],
            r["currency"],
            _fmt_qty(r["quantity"]),
            f"{r['avg_cost_native']:,.4f}",
            f"{r['avg_cost_base']:,.4f}",
            _fmt_eur(r["total_cost_basis_base"]),
            f"{pct:.1f}%",
            pnl_str,
        )
    console.print(table)


@show_app.command("trades")
def show_trades(
    symbol: Optional[str] = typer.Option(None, "--symbol", "-s", help="Filter by symbol."),
    since: Optional[str] = typer.Option(
        None, "--since", help="Trades on/after this date (YYYY-MM-DD)."
    ),
    account: Optional[str] = typer.Option(None, "--account", "-a", help="Account id filter."),
    limit: int = typer.Option(50, "--limit", "-l", help="Max rows. Default 50."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON instead of table."),
) -> None:
    """Show recent trades from ledger_trades."""
    with open_db() as conn:
        sql = (
            "SELECT trade_dt, account_id, symbol, asset_class, buy_sell, "
            "quantity_signed, trade_price, currency, proceeds, ib_commission, "
            "taxes, other_fees, fx_rate_to_base, open_close "
            "FROM ledger_trades WHERE 1=1"
        )
        params: list = []
        if symbol:
            sql += " AND symbol = ?"
            params.append(symbol.upper())
        if since:
            sql += " AND trade_dt >= ?"
            params.append(since)
        if account:
            sql += " AND account_id = ?"
            params.append(account)
        sql += " ORDER BY trade_dt DESC LIMIT ?"
        params.append(limit)
        rows = conn.execute(sql, params).fetchall()

    if not rows:
        console.print("[yellow]No trades match.[/yellow]")
        raise typer.Exit(code=1)

    if as_json:
        console.print_json(json.dumps([dict(r) for r in rows]))
        return

    title = f"Trades  ·  {len(rows)} rows"
    if symbol:
        title += f"  ·  {symbol.upper()}"
    if since:
        title += f"  ·  since {since}"

    table = Table(title=title, box=box.SIMPLE_HEAD, header_style="bold cyan")
    table.add_column("Date")
    table.add_column("Side")
    table.add_column("Symbol", style="bold")
    table.add_column("Class")
    table.add_column("Qty", justify="right")
    table.add_column("Price", justify="right")
    table.add_column("CCY")
    table.add_column("Proceeds (native)", justify="right")
    table.add_column("Notional (EUR)", justify="right")
    table.add_column("Fees (native)", justify="right")
    table.add_column("O/C")

    for r in rows:
        side = r["buy_sell"]
        side_str = f"[green]{side}[/green]" if side == "BUY" else f"[red]{side}[/red]"
        notional_eur = r["proceeds"] * (r["fx_rate_to_base"] or 1.0)
        fees = (r["ib_commission"] or 0) + (r["taxes"] or 0) + (r["other_fees"] or 0)
        table.add_row(
            r["trade_dt"][:10],
            side_str,
            r["symbol"],
            r["asset_class"],
            _fmt_qty(r["quantity_signed"]),
            f"{r['trade_price']:,.4f}",
            r["currency"],
            f"{r['proceeds']:,.2f}",
            _fmt_eur(notional_eur),
            f"{fees:,.2f}",
            r["open_close"] or "-",
        )
    console.print(table)


@show_app.command("drift")
def show_drift(
    date: Optional[str] = typer.Option(
        None, "--date", "-d", help="Snapshot date YYYY-MM-DD. Default: latest."
    ),
    account: Optional[str] = typer.Option(None, "--account", "-a"),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON instead of table."),
) -> None:
    """Diff ledger-derived positions vs latest broker-reported positions.

    Surfaces symbols where FIFO replay disagrees with what IBKR says you own.
    Almost always caused by trades that predate the Flex token's 365-day window.
    """
    from pathlib import Path
    from tradingagents.dataflows.ibkr import flex_parser

    with open_db() as conn:
        pull_row = conn.execute(
            "SELECT run_id, xml_path, query_id, pulled_at FROM flex_pulls "
            "WHERE status = 'ok' AND query_id != 0 AND position_count > 0 "
            "ORDER BY pulled_at DESC LIMIT 1"
        ).fetchone()
        # latest snapshot date is needed only as fallback when broker XML has no report_date
        latest_snap_date = _latest_snapshot_date(conn, account)

        zero_trade_symbols = {
            r["symbol"]
            for r in conn.execute(
                "SELECT DISTINCT p.symbol FROM positions_snapshot p "
                "WHERE p.as_of_date = ? AND NOT EXISTS ("
                "  SELECT 1 FROM ledger_trades t "
                "  WHERE t.con_id = p.con_id AND t.account_id = p.account_id"
                ")",
                (as_of,),
            ).fetchall()
        }

    if not pull_row:
        console.print(
            "[red]No Activity Flex pull with positions found. "
            "Run `tradingagents ledger pull --kind activity-daily` (or activity-ytd) first.[/red]"
        )
        raise typer.Exit(code=2)

    xml_path = Path(pull_row["xml_path"])
    if not xml_path.exists():
        console.print(f"[red]XML missing on disk: {xml_path}[/red]")
        raise typer.Exit(code=2)

    parsed = flex_parser.parse_activity_xml(
        xml_path.read_bytes(),
        run_id=pull_row["run_id"],
        query_id=int(pull_row["query_id"]),
        pulled_at=float(pull_row["pulled_at"]),
        xml_path=str(xml_path),
        xml_sha256="",
    )

    broker_dates = sorted({p.report_date for p in parsed.positions if p.report_date})
    if date:
        as_of = date
    elif broker_dates:
        as_of = broker_dates[-1]
    else:
        as_of = latest_snap_date
    if not as_of:
        console.print("[yellow]No reference date resolvable.[/yellow]")
        raise typer.Exit(code=1)

    with open_db() as conn:
        sql = (
            "SELECT con_id, symbol, asset_class, currency, quantity, "
            "avg_cost_native, total_cost_basis_base "
            "FROM positions_snapshot WHERE as_of_date = ?"
        )
        params: list = [as_of]
        if account:
            sql += " AND account_id = ?"
            params.append(account)
        ledger_rows = conn.execute(sql, params).fetchall()

        zero_trade_symbols = {
            r["symbol"]
            for r in conn.execute(
                "SELECT DISTINCT p.symbol FROM positions_snapshot p "
                "WHERE p.as_of_date = ? AND NOT EXISTS ("
                "  SELECT 1 FROM ledger_trades t "
                "  WHERE t.con_id = p.con_id AND t.account_id = p.account_id"
                ")",
                (as_of,),
            ).fetchall()
        }

    if not ledger_rows:
        console.print(
            f"[yellow]No positions_snapshot for {as_of}. "
            f"Run `tradingagents ledger snapshot --as-of {as_of}` first.[/yellow]"
        )
        raise typer.Exit(code=1)

    broker = {
        p.con_id: p
        for p in parsed.positions
        if p.report_date is None or p.report_date == as_of
    }
    ledger = {r["con_id"]: r for r in ledger_rows}

    all_conids = set(ledger) | set(broker)
    rows = []
    for cid in all_conids:
        l = ledger.get(cid)
        b = broker.get(cid)
        sym = (l["symbol"] if l else b.symbol) if (l or b) else "?"
        l_qty = l["quantity"] if l else 0.0
        b_qty = b.quantity if b else 0.0
        delta = b_qty - l_qty
        if abs(delta) < 1e-6:
            continue
        if l is None:
            cause = "broker only — no ledger trades"
        elif b is None:
            cause = "ledger only — broker doesn't report"
        elif sym in zero_trade_symbols:
            cause = "no trades in ledger (pre-Flex purchase?)"
        else:
            cause = "trade history incomplete"
        rows.append({
            "con_id": cid,
            "symbol": sym,
            "broker_qty": b_qty,
            "ledger_qty": l_qty,
            "delta": delta,
            "cause": cause,
        })
    rows.sort(key=lambda r: -abs(r["delta"]))

    if as_json:
        console.print_json(json.dumps({
            "as_of_date": as_of,
            "broker_pull_run_id": pull_row["run_id"],
            "drift_count": len(rows),
            "drift": rows,
        }))
        return

    if not rows:
        console.print(f"[green]No drift detected for {as_of}.[/green]")
        return

    table = Table(
        title=f"Drift @ {as_of}  ·  {len(rows)} mismatches  ·  broker pull {pull_row['run_id']}",
        box=box.SIMPLE_HEAD,
        header_style="bold cyan",
    )
    table.add_column("Symbol", style="bold")
    table.add_column("Broker Qty", justify="right")
    table.add_column("Ledger Qty", justify="right")
    table.add_column("Delta", justify="right")
    table.add_column("Likely Cause")

    for r in rows:
        delta = r["delta"]
        delta_color = "yellow" if abs(delta) > 0 else "white"
        table.add_row(
            r["symbol"],
            _fmt_qty(r["broker_qty"]),
            _fmt_qty(r["ledger_qty"]),
            f"[{delta_color}]{'+' if delta > 0 else ''}{_fmt_qty(delta)}[/{delta_color}]",
            r["cause"],
        )
    console.print(table)
    console.print()
    console.print(
        "[dim]Drift is expected for positions purchased before the Flex 365-day "
        "lookback window. See docs/setup/IBKR-SETUP.md → Drift & Reconciliation.[/dim]"
    )


@show_app.command("summary")
def show_summary(
    date: Optional[str] = typer.Option(None, "--date", "-d", help="Snapshot date. Default: latest."),
    account: Optional[str] = typer.Option(None, "--account", "-a", help="Account id filter."),
    as_json: bool = typer.Option(False, "--json", help="Emit JSON instead of formatted text."),
) -> None:
    """One-screen overview: NAV (cost basis), allocation, last pull, last reconciliation."""
    with open_db() as conn:
        as_of = date or _latest_snapshot_date(conn, account)
        if not as_of:
            console.print("[yellow]No positions_snapshot rows found.[/yellow]")
            raise typer.Exit(code=1)

        pos_sql = (
            "SELECT asset_class, currency, quantity, total_cost_basis_base, realized_pnl_ytd_base "
            "FROM positions_snapshot WHERE as_of_date = ?"
        )
        pos_params: list = [as_of]
        if account:
            pos_sql += " AND account_id = ?"
            pos_params.append(account)
        positions = conn.execute(pos_sql, pos_params).fetchall()

        last_pull = conn.execute(
            "SELECT run_id, query_id, pulled_at, period_from, period_to, "
            "trade_count, position_count, status, error_message "
            "FROM flex_pulls ORDER BY pulled_at DESC LIMIT 1"
        ).fetchone()

        last_recon = conn.execute(
            "SELECT MAX(reconciled_at) as last, "
            "SUM(CASE WHEN severity='OK' THEN 1 ELSE 0 END) as ok, "
            "SUM(CASE WHEN severity!='OK' THEN 1 ELSE 0 END) as issues "
            "FROM reconciliation_log WHERE as_of_date = ?",
            (as_of,),
        ).fetchone()

        trade_count_total = conn.execute(
            "SELECT COUNT(*) FROM ledger_trades" + (" WHERE account_id = ?" if account else ""),
            (account,) if account else (),
        ).fetchone()[0]

    if not positions:
        console.print(f"[yellow]No positions for {as_of}.[/yellow]")
        raise typer.Exit(code=1)

    nav_cost_eur = sum(p["total_cost_basis_base"] for p in positions)
    pnl_ytd_eur = sum(p["realized_pnl_ytd_base"] for p in positions)
    by_class: dict[str, float] = {}
    for p in positions:
        by_class[p["asset_class"]] = by_class.get(p["asset_class"], 0) + p["total_cost_basis_base"]

    if as_json:
        payload = {
            "as_of_date": as_of,
            "account_id": account,
            "nav_cost_basis_eur": round(nav_cost_eur, 2),
            "realized_pnl_ytd_eur": round(pnl_ytd_eur, 2),
            "position_count": len(positions),
            "trade_count_total": trade_count_total,
            "allocation_by_class": {k: round(v, 2) for k, v in by_class.items()},
            "last_flex_pull": dict(last_pull) if last_pull else None,
            "reconciliation_for_date": dict(last_recon) if last_recon else None,
        }
        console.print_json(json.dumps(payload))
        return

    header = Table.grid(padding=(0, 2))
    header.add_column(style="dim")
    header.add_column(style="bold")
    header.add_row("As of", as_of)
    header.add_row("Account", account or "(all)")
    header.add_row("Positions", str(len(positions)))
    header.add_row("Trades (lifetime)", str(trade_count_total))
    header.add_row("Cost basis NAV", _fmt_eur(nav_cost_eur))
    pnl_color = "green" if pnl_ytd_eur > 0 else ("red" if pnl_ytd_eur < 0 else "white")
    header.add_row("Realized P/L YTD", f"[{pnl_color}]{_fmt_eur(pnl_ytd_eur)}[/{pnl_color}]")
    console.print(header)
    console.print("[dim]Note: NAV is cost basis. Market value requires PriceCache (M2).[/dim]")
    console.print()

    alloc = Table(title="Allocation by asset class (cost basis)", box=box.SIMPLE_HEAD, header_style="bold cyan")
    alloc.add_column("Class")
    alloc.add_column("Cost Basis (EUR)", justify="right")
    alloc.add_column("% Book", justify="right")
    for cls, val in sorted(by_class.items(), key=lambda kv: -kv[1]):
        pct = (val / nav_cost_eur * 100) if nav_cost_eur else 0.0
        alloc.add_row(cls, _fmt_eur(val), f"{pct:.1f}%")
    console.print(alloc)
    console.print()

    if last_pull:
        from datetime import datetime as _dt
        pulled = _dt.fromtimestamp(last_pull["pulled_at"]).strftime("%Y-%m-%d %H:%M:%S")
        status = last_pull["status"]
        status_color = "green" if status == "ok" else "red"
        console.print(
            f"[dim]Last Flex pull:[/dim] [{status_color}]{status}[/{status_color}]  "
            f"·  query {last_pull['query_id']}  ·  {pulled}  "
            f"·  trades {last_pull['trade_count']} positions {last_pull['position_count']}"
        )
        if last_pull["error_message"]:
            console.print(f"[red]  error: {last_pull['error_message']}[/red]")

    if last_recon and last_recon["last"]:
        ok = last_recon["ok"] or 0
        issues = last_recon["issues"] or 0
        color = "green" if issues == 0 else "yellow"
        console.print(
            f"[dim]Reconciliation for {as_of}:[/dim] "
            f"[{color}]{ok} OK · {issues} issues[/{color}]"
        )
    else:
        console.print(f"[dim]Reconciliation for {as_of}:[/dim] [yellow]none recorded[/yellow]")


# ---------------------------------------------------------------------------
# Write operations: pull, snapshot, reconcile, refresh
# ---------------------------------------------------------------------------


def _resolve_account(account: Optional[str]) -> str:
    """Resolve account id: explicit flag → IBKR_ACCOUNT_ID env → DB inference.

    No hardcoded fallback. Raises typer.Exit(2) if all three fail so the user
    sees an explicit error instead of operating on the wrong account.
    """
    if account:
        return account
    import os as _os
    env_acct = _os.environ.get("IBKR_ACCOUNT_ID")
    if env_acct:
        return env_acct
    with open_db() as conn:
        row = conn.execute(
            "SELECT account_id, COUNT(*) AS n FROM ledger_trades "
            "GROUP BY account_id ORDER BY n DESC LIMIT 1"
        ).fetchone()
    if row and row["account_id"]:
        return row["account_id"]
    console.print(
        "[red]error: account id not resolvable. Pass --account, set "
        "IBKR_ACCOUNT_ID in .env, or run `tradingagents ledger pull` "
        "first to populate the ledger.[/red]"
    )
    raise typer.Exit(code=2)


def _latest_activity_pull_run_id(conn: sqlite3.Connection, daily_query_id: Optional[int]) -> Optional[str]:
    if daily_query_id is None:
        row = conn.execute(
            "SELECT run_id FROM flex_pulls WHERE status = 'ok' AND query_id != 0 "
            "ORDER BY pulled_at DESC LIMIT 1"
        ).fetchone()
    else:
        row = conn.execute(
            "SELECT run_id FROM flex_pulls WHERE status = 'ok' AND query_id = ? "
            "ORDER BY pulled_at DESC LIMIT 1",
            (daily_query_id,),
        ).fetchone()
    return row["run_id"] if row else None


@ledger_app.command("pull")
def cmd_pull(
    kind: Optional[str] = typer.Option(
        None, "--kind", "-k",
        help="One of: tcf, activity-daily, activity-ytd. Default: pull both tcf + activity-daily.",
    ),
    query_id: Optional[int] = typer.Option(None, "--query-id", help="Override configured query id."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Fetch + parse, skip DB write."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Pull from IBKR Flex Web Service into ledger.db."""
    if kind is None:
        kinds = ["tcf", "activity-daily"]
        console.print("[dim]No --kind given. Pulling daily set: tcf + activity-daily.[/dim]")
    else:
        kinds = [kind]

    rc_total = 0
    for k in kinds:
        argv = ["--kind", k]
        if query_id is not None:
            argv += ["--query-id", str(query_id)]
        if dry_run:
            argv += ["--dry-run"]
        if verbose:
            argv += ["--verbose"]
        console.rule(f"[bold cyan]pull --kind {k}")
        rc = _ledger_pull_mod.main(argv)
        rc_total |= rc
    raise typer.Exit(code=rc_total)


@ledger_app.command("snapshot")
def cmd_snapshot(
    as_of: str = typer.Option(..., "--as-of", "-d", help="As-of date (YYYY-MM-DD)."),
    account: Optional[str] = typer.Option(None, "--account", "-a"),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Rebuild positions_snapshot for one (account, as-of) by FIFO replay."""
    account = _resolve_account(account)
    argv = ["--account", account, "--as-of", as_of]
    if verbose:
        argv += ["--verbose"]
    rc = _ledger_snapshot_mod.main(argv)
    raise typer.Exit(code=rc)


@ledger_app.command("reconcile")
def cmd_reconcile(
    as_of: str = typer.Option(..., "--as-of", "-d", help="As-of date (YYYY-MM-DD)."),
    account: Optional[str] = typer.Option(None, "--account", "-a"),
    from_pull: Optional[str] = typer.Option(
        None, "--from-pull",
        help="flex_pulls.run_id of an Activity Flex pull. Default: latest activity-daily pull.",
    ),
    from_csv: Optional[str] = typer.Option(None, "--from-csv", help="Path to an Activity Statement CSV."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """Diff ledger-derived positions vs broker-reported positions."""
    account = _resolve_account(account)

    if from_pull and from_csv:
        console.print("[red]error: pass only one of --from-pull / --from-csv[/red]")
        raise typer.Exit(code=2)

    if not from_pull and not from_csv:
        from tradingagents.default_config import DEFAULT_CONFIG
        daily_qid = DEFAULT_CONFIG.get("ibkr_flex_query_id_activity_daily")
        try:
            daily_qid_int = int(daily_qid) if daily_qid else None
        except ValueError:
            daily_qid_int = None
        with open_db() as conn:
            from_pull = _latest_activity_pull_run_id(conn, daily_qid_int)
        if not from_pull:
            console.print(
                "[red]error: no Activity Flex pull found in flex_pulls. "
                "Run `tradingagents ledger pull` first or pass --from-csv.[/red]"
            )
            raise typer.Exit(code=2)
        console.print(f"[dim]Using latest activity pull: {from_pull}[/dim]")

    argv = ["--account", account, "--as-of", as_of]
    if from_pull:
        argv += ["--from-pull", from_pull]
    else:
        argv += ["--from-csv", from_csv]
    if verbose:
        argv += ["--verbose"]
    rc = _ledger_reconcile_mod.main(argv)
    raise typer.Exit(code=rc)


@ledger_app.command("refresh")
def cmd_refresh(
    as_of: Optional[str] = typer.Option(
        None, "--as-of", "-d",
        help="As-of date for snapshot + reconcile. Default: today.",
    ),
    account: Optional[str] = typer.Option(None, "--account", "-a"),
    skip_pull: bool = typer.Option(False, "--skip-pull", help="Skip the Flex pull step."),
    verbose: bool = typer.Option(False, "--verbose", "-v"),
) -> None:
    """One-shot: pull (tcf + activity-daily) → snapshot → reconcile."""
    import datetime as _dt
    account = _resolve_account(account)
    as_of = as_of or _dt.date.today().isoformat()

    if not skip_pull:
        for k in ("tcf", "activity-daily"):
            console.rule(f"[bold cyan]pull --kind {k}")
            argv = ["--kind", k]
            if verbose:
                argv += ["--verbose"]
            rc = _ledger_pull_mod.main(argv)
            if rc != 0:
                console.print(f"[red]pull --kind {k} failed (rc={rc}). Aborting refresh.[/red]")
                raise typer.Exit(code=rc)

    console.rule(f"[bold cyan]snapshot --account {account} --as-of {as_of}")
    rc = _ledger_snapshot_mod.main(["--account", account, "--as-of", as_of] + (["--verbose"] if verbose else []))
    if rc != 0:
        console.print(f"[red]snapshot failed (rc={rc}). Aborting refresh.[/red]")
        raise typer.Exit(code=rc)

    from tradingagents.default_config import DEFAULT_CONFIG
    daily_qid = DEFAULT_CONFIG.get("ibkr_flex_query_id_activity_daily")
    try:
        daily_qid_int = int(daily_qid) if daily_qid else None
    except ValueError:
        daily_qid_int = None
    with open_db() as conn:
        run_id = _latest_activity_pull_run_id(conn, daily_qid_int)
    if not run_id:
        console.print("[yellow]No Activity pull found — skipping reconcile step.[/yellow]")
        raise typer.Exit(code=0)

    console.rule(f"[bold cyan]reconcile --from-pull {run_id}")
    rc = _ledger_reconcile_mod.main(
        ["--account", account, "--as-of", as_of, "--from-pull", run_id]
        + (["--verbose"] if verbose else [])
    )
    raise typer.Exit(code=rc)
