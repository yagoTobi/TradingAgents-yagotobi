"""Rich-based TUI rendering for the CLI live view.

Builds the layout and updates panels (header, progress, messages, analysis,
footer stats). Reads state from a MessageBuffer; writes nothing.
"""

from __future__ import annotations

import time

from rich import box
from rich.layout import Layout
from rich.markdown import Markdown
from rich.panel import Panel
from rich.spinner import Spinner
from rich.table import Table
from rich.text import Text

from cli.messages import format_tool_args
from tradingagents.roster import ANALYST_AGENTS, ANALYST_ORDER, FIXED_TEAMS


def create_layout():
    """Build the Rich ``Layout`` tree (header, progress, messages, analysis, footer) for the live view."""
    layout = Layout()
    layout.split_column(
        Layout(name="header", size=3),
        Layout(name="main"),
        Layout(name="footer", size=3),
    )
    layout["main"].split_column(
        Layout(name="upper", ratio=3), Layout(name="analysis", ratio=5)
    )
    layout["upper"].split_row(
        Layout(name="progress", ratio=2), Layout(name="messages", ratio=3)
    )
    return layout


def format_tokens(n):
    """Format a token count compactly, abbreviating thousands (``1234`` -> ``1.2k``)."""
    if n >= 1000:
        return f"{n/1000:.1f}k"
    return str(n)


def _render_header(layout):
    layout["header"].update(
        Panel(
            "[bold green]Welcome to TradingAgents CLI[/bold green]\n"
            "[dim]© [Tauric Research](https://github.com/TauricResearch)[/dim]",
            title="Welcome to TradingAgents",
            border_style="green",
            padding=(1, 2),
            expand=True,
        )
    )


def _status_cell(status):
    if status == "in_progress":
        return Spinner("dots", text="[blue]in_progress[/blue]", style="bold cyan")
    color = {"pending": "yellow", "completed": "green", "error": "red"}.get(status, "white")
    return f"[{color}]{status}[/{color}]"


def _render_progress(layout, message_buffer):
    progress_table = Table(
        show_header=True,
        header_style="bold magenta",
        show_footer=False,
        box=box.SIMPLE_HEAD,
        title=None,
        padding=(0, 2),
        expand=True,
    )
    progress_table.add_column("Team", style="cyan", justify="center", width=20)
    progress_table.add_column("Agent", style="green", justify="center", width=20)
    progress_table.add_column("Status", style="yellow", justify="center", width=20)

    all_teams = {
        "Analyst Team": [ANALYST_AGENTS[key] for key in ANALYST_ORDER],
        **FIXED_TEAMS,
    }

    teams = {}
    for team, agents in all_teams.items():
        active = [a for a in agents if a in message_buffer.agent_status]
        if active:
            teams[team] = active

    for team, agents in teams.items():
        first = agents[0]
        progress_table.add_row(
            team,
            first,
            _status_cell(message_buffer.agent_status.get(first, "pending")),
        )
        for agent in agents[1:]:
            progress_table.add_row(
                "",
                agent,
                _status_cell(message_buffer.agent_status.get(agent, "pending")),
            )
        progress_table.add_row("─" * 20, "─" * 20, "─" * 20, style="dim")

    layout["progress"].update(
        Panel(progress_table, title="Progress", border_style="cyan", padding=(1, 2))
    )


def _render_messages(layout, message_buffer):
    messages_table = Table(
        show_header=True,
        header_style="bold magenta",
        show_footer=False,
        expand=True,
        box=box.MINIMAL,
        show_lines=True,
        padding=(0, 1),
    )
    messages_table.add_column("Time", style="cyan", width=8, justify="center")
    messages_table.add_column("Type", style="green", width=10, justify="center")
    messages_table.add_column("Content", style="white", no_wrap=False, ratio=1)

    all_messages = []
    for timestamp, tool_name, args in message_buffer.tool_calls:
        all_messages.append((timestamp, "Tool", f"{tool_name}: {format_tool_args(args)}"))
    for timestamp, msg_type, content in message_buffer.messages:
        s = str(content) if content else ""
        if len(s) > 200:
            s = s[:197] + "..."
        all_messages.append((timestamp, msg_type, s))

    all_messages.sort(key=lambda x: x[0], reverse=True)
    for timestamp, msg_type, content in all_messages[:12]:
        messages_table.add_row(timestamp, msg_type, Text(content, overflow="fold"))

    layout["messages"].update(
        Panel(messages_table, title="Messages & Tools", border_style="blue", padding=(1, 2))
    )


def _render_analysis(layout, message_buffer):
    if message_buffer.current_report:
        layout["analysis"].update(
            Panel(
                Markdown(message_buffer.current_report),
                title="Current Report",
                border_style="green",
                padding=(1, 2),
            )
        )
    else:
        layout["analysis"].update(
            Panel(
                "[italic]Waiting for analysis report...[/italic]",
                title="Current Report",
                border_style="green",
                padding=(1, 2),
            )
        )


def _render_footer(layout, message_buffer, stats_handler, start_time):
    agents_completed = sum(
        1 for status in message_buffer.agent_status.values() if status == "completed"
    )
    agents_total = len(message_buffer.agent_status)
    reports_completed = message_buffer.get_completed_reports_count()
    reports_total = len(message_buffer.report_sections)

    stats_parts = [f"Agents: {agents_completed}/{agents_total}"]

    if stats_handler:
        stats = stats_handler.get_stats()
        stats_parts.append(f"LLM: {stats['llm_calls']}")
        stats_parts.append(f"Tools: {stats['tool_calls']}")
        if stats["tokens_in"] > 0 or stats["tokens_out"] > 0:
            tokens_str = f"Tokens: {format_tokens(stats['tokens_in'])}↑ {format_tokens(stats['tokens_out'])}↓"
        else:
            tokens_str = "Tokens: --"
        stats_parts.append(tokens_str)
        cost = stats.get("cost_usd", 0.0)
        if cost > 0:
            cost_str = f"${cost:.2f}" if cost >= 0.01 else f"${cost:.4f}"
            stats_parts.append(f"Cost: {cost_str}")

    stats_parts.append(f"Reports: {reports_completed}/{reports_total}")

    if start_time:
        elapsed = time.time() - start_time
        stats_parts.append(f"⏱ {int(elapsed // 60):02d}:{int(elapsed % 60):02d}")

    stats_table = Table(show_header=False, box=None, padding=(0, 2), expand=True)
    stats_table.add_column("Stats", justify="center")
    stats_table.add_row(" | ".join(stats_parts))
    layout["footer"].update(Panel(stats_table, border_style="grey50"))


def update_display(layout, message_buffer, spinner_text=None, stats_handler=None, start_time=None):
    """Repaint every panel (header, progress, messages, analysis, footer) from the buffer's state."""
    _render_header(layout)
    _render_progress(layout, message_buffer)
    _render_messages(layout, message_buffer)
    _render_analysis(layout, message_buffer)
    _render_footer(layout, message_buffer, stats_handler, start_time)
