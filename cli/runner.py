"""End-to-end analysis run: orchestrates prompts, graph stream, persistence."""

from __future__ import annotations

import datetime
import time
import traceback
from functools import wraps
from pathlib import Path

import typer
from rich.console import Console
from rich.live import Live

from cli.buffer import ANALYST_ORDER, MessageBuffer
from cli.display import create_layout, update_display
from cli.messages import (
    classify_message_type,
    update_analyst_statuses,
    update_research_team_status,
)
from cli.prompts import get_user_selections
from cli.reports import display_complete_report, save_report_to_disk
from cli.stats_handler import StatsCallbackHandler
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.graph.trading_graph import TradingAgentsGraph
from tradingagents.storage.analysis_store import (
    make_run_id,
    open_db,
    record_run_completed,
    record_run_started,
)
from tradingagents.storage.artifacts import run_artifact_paths
from tradingagents.storage.parsing import (
    extract_decision,
    parse_horizon,
    parse_price_target,
)

console = Console()


def _build_config(selections, checkpoint):
    config = DEFAULT_CONFIG.copy()
    config["max_debate_rounds"] = selections["research_depth"]
    config["max_risk_discuss_rounds"] = selections["research_depth"]
    config["quick_think_llm"] = selections["shallow_thinker"]
    config["deep_think_llm"] = selections["deep_thinker"]
    config["backend_url"] = selections["backend_url"]
    config["llm_provider"] = selections["llm_provider"].lower()
    config["google_thinking_level"] = selections.get("google_thinking_level")
    config["openai_reasoning_effort"] = selections.get("openai_reasoning_effort")
    config["anthropic_effort"] = selections.get("anthropic_effort")
    config["output_language"] = selections.get("output_language", "English")
    config["checkpoint_enabled"] = checkpoint
    return config


def _wire_log_decorators(buffer: MessageBuffer, log_file: Path, report_dir: Path):
    """Decorate buffer mutators to also write to disk during the run."""

    def save_message_decorator(obj, func_name):
        func = getattr(obj, func_name)

        @wraps(func)
        def wrapper(*args, **kwargs):
            func(*args, **kwargs)
            timestamp, message_type, content = obj.messages[-1]
            content = content.replace("\n", " ")
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(f"{timestamp} [{message_type}] {content}\n")

        return wrapper

    def save_tool_call_decorator(obj, func_name):
        func = getattr(obj, func_name)

        @wraps(func)
        def wrapper(*args, **kwargs):
            func(*args, **kwargs)
            timestamp, tool_name, args = obj.tool_calls[-1]
            args_str = ", ".join(f"{k}={v}" for k, v in args.items())
            with open(log_file, "a", encoding="utf-8") as f:
                f.write(f"{timestamp} [Tool Call] {tool_name}({args_str})\n")

        return wrapper

    def save_report_section_decorator(obj, func_name):
        func = getattr(obj, func_name)

        @wraps(func)
        def wrapper(section_name, content):
            func(section_name, content)
            if section_name in obj.report_sections and obj.report_sections[section_name] is not None:
                content = obj.report_sections[section_name]
                if content:
                    file_name = f"{section_name}.md"
                    text = "\n".join(str(item) for item in content) if isinstance(content, list) else content
                    with open(report_dir / file_name, "w", encoding="utf-8") as f:
                        f.write(text)

        return wrapper

    buffer.add_message = save_message_decorator(buffer, "add_message")
    buffer.add_tool_call = save_tool_call_decorator(buffer, "add_tool_call")
    buffer.update_report_section = save_report_section_decorator(buffer, "update_report_section")


def _ingest_chunk_messages(buffer: MessageBuffer, chunk):
    """Pull message + tool_call entries off a graph chunk into the buffer."""
    for message in chunk.get("messages", []):
        msg_id = getattr(message, "id", None)
        if msg_id is not None:
            if msg_id in buffer._processed_message_ids:
                continue
            buffer._processed_message_ids.add(msg_id)

        msg_type, content = classify_message_type(message)
        if content and content.strip():
            buffer.add_message(msg_type, content)

        if hasattr(message, "tool_calls") and message.tool_calls:
            for tool_call in message.tool_calls:
                if isinstance(tool_call, dict):
                    buffer.add_tool_call(tool_call["name"], tool_call["args"])
                else:
                    buffer.add_tool_call(tool_call.name, tool_call.args)


def _process_research_debate(buffer: MessageBuffer, debate_state):
    bull_hist = debate_state.get("bull_history", "").strip()
    bear_hist = debate_state.get("bear_history", "").strip()
    judge = debate_state.get("judge_decision", "").strip()

    if bull_hist or bear_hist:
        update_research_team_status(buffer, "in_progress")
    if bull_hist:
        buffer.update_report_section("investment_plan", f"### Bull Researcher Analysis\n{bull_hist}")
    if bear_hist:
        buffer.update_report_section("investment_plan", f"### Bear Researcher Analysis\n{bear_hist}")
    if judge:
        buffer.update_report_section("investment_plan", f"### Research Manager Decision\n{judge}")
        update_research_team_status(buffer, "completed")
        buffer.update_agent_status("Trader", "in_progress")


def _process_risk_debate(buffer: MessageBuffer, risk_state):
    agg_hist = risk_state.get("aggressive_history", "").strip()
    con_hist = risk_state.get("conservative_history", "").strip()
    neu_hist = risk_state.get("neutral_history", "").strip()
    judge = risk_state.get("judge_decision", "").strip()

    if agg_hist:
        if buffer.agent_status.get("Aggressive Analyst") != "completed":
            buffer.update_agent_status("Aggressive Analyst", "in_progress")
        buffer.update_report_section("final_trade_decision", f"### Aggressive Analyst Analysis\n{agg_hist}")
    if con_hist:
        if buffer.agent_status.get("Conservative Analyst") != "completed":
            buffer.update_agent_status("Conservative Analyst", "in_progress")
        buffer.update_report_section("final_trade_decision", f"### Conservative Analyst Analysis\n{con_hist}")
    if neu_hist:
        if buffer.agent_status.get("Neutral Analyst") != "completed":
            buffer.update_agent_status("Neutral Analyst", "in_progress")
        buffer.update_report_section("final_trade_decision", f"### Neutral Analyst Analysis\n{neu_hist}")
    if judge:  # noqa: SIM102  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
        if buffer.agent_status.get("Portfolio Manager") != "completed":
            buffer.update_agent_status("Portfolio Manager", "in_progress")
            buffer.update_report_section("final_trade_decision", f"### Portfolio Manager Decision\n{judge}")
            buffer.update_agent_status("Aggressive Analyst", "completed")
            buffer.update_agent_status("Conservative Analyst", "completed")
            buffer.update_agent_status("Neutral Analyst", "completed")
            buffer.update_agent_status("Portfolio Manager", "completed")


def _record_run_started(cli_run_id, selections, start_time, config, selected_analyst_keys):
    try:
        with open_db() as conn:
            record_run_started(
                conn,
                run_id=cli_run_id,
                ticker=selections["ticker"],
                trade_date=selections["analysis_date"],
                started_at=start_time,
                source="cli",
                llm_provider=config["llm_provider"],
                deep_think_llm=config["deep_think_llm"],
                quick_think_llm=config["quick_think_llm"],
                analysts=selected_analyst_keys,
                research_depth=config["max_debate_rounds"],
                output_language=config.get("output_language"),
            )
    except Exception:
        traceback.print_exc()


def _persist_state_log(graph, selections, final_state, config, cli_meta):
    try:
        return str(
            graph._log_state(
                selections["analysis_date"],
                final_state,
                ticker=selections["ticker"],
                meta=cli_meta,
                run_id=cli_meta["run_id"],
            )
        )
    except Exception:
        traceback.print_exc()
        return None


def _record_run_completed(cli_run_id, final_state, decision, run_completed_at,
                          stats_snapshot, state_log_path_str, report_dir):
    try:
        final_decision_text = final_state.get("final_trade_decision") or ""
        rating_raw, decision_bucket = extract_decision(final_decision_text)
        if not rating_raw:
            rating_raw, decision_bucket = decision, (decision or "").upper() or None
        price_target = parse_price_target(final_decision_text)
        h_min, h_max, h_raw = parse_horizon(final_decision_text)
        with open_db() as conn:
            record_run_completed(
                conn,
                run_id=cli_run_id,
                completed_at=run_completed_at,
                rating_raw=rating_raw,
                decision_bucket=decision_bucket,
                price_target=price_target,
                horizon_days_min=h_min,
                horizon_days_max=h_max,
                horizon_raw=h_raw,
                llm_calls=stats_snapshot.get("llm_calls", 0),
                tool_calls=stats_snapshot.get("tool_calls", 0),
                tokens_in=stats_snapshot.get("tokens_in", 0),
                tokens_out=stats_snapshot.get("tokens_out", 0),
                state_log_path=state_log_path_str,
                reports_dir=str(report_dir),
                pretty_report_dir=None,
                state_summary=None,
            )
    except Exception:
        traceback.print_exc()


def _post_run_save_prompt(final_state, ticker, cli_run_id, run_meta=None):
    save_choice = typer.prompt("Save report?", default="Y").strip().upper()
    if save_choice not in ("Y", "YES", ""):
        return
    timestamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    default_path = Path.cwd() / "reports" / f"{ticker}_{timestamp}"
    save_path_str = typer.prompt(
        "Save path (press Enter for default)",
        default=str(default_path),
    ).strip()
    save_path = Path(save_path_str)
    try:
        report_file = save_report_to_disk(final_state, ticker, save_path, run_meta=run_meta)
        console.print(f"\n[green]✓ Report saved to:[/green] {save_path.resolve()}")
        console.print(f"  [dim]Complete report:[/dim] {report_file.name}")
        try:
            with open_db() as conn:
                conn.execute(
                    "UPDATE analyses SET pretty_report_dir = ? WHERE run_id = ?",
                    (str(save_path.resolve()), cli_run_id),
                )
        except Exception:
            traceback.print_exc()
    except Exception as e:
        console.print(f"[red]Error saving report: {e}[/red]")


def run_analysis(
    checkpoint: bool = False,
    preset_ticker: str | None = None,
    use_defaults: bool = False,
):
    """Run one interactive CLI analysis end to end: gather selections, build the graph, stream progress live, and persist the report."""
    selections = get_user_selections(preset_ticker=preset_ticker, use_defaults=use_defaults)
    config = _build_config(selections, checkpoint)

    stats_handler = StatsCallbackHandler(provider=config["llm_provider"])

    selected_set = {a.value for a in selections["analysts"]}
    selected_analyst_keys = [a for a in ANALYST_ORDER if a in selected_set]

    graph = TradingAgentsGraph(
        selected_analyst_keys,
        config=config,
        debug=True,
        callbacks=[stats_handler],
    )

    buffer = MessageBuffer()
    buffer.init_for_analysis(selected_analyst_keys)

    start_time = time.time()
    cli_run_id = make_run_id(selections["ticker"], selections["analysis_date"], start_time)
    _record_run_started(cli_run_id, selections, start_time, config, selected_analyst_keys)

    artifact_paths = run_artifact_paths(
        config["results_dir"],
        ticker=selections["ticker"],
        trade_date=selections["analysis_date"],
        run_id=cli_run_id,
    )
    artifact_paths.root.mkdir(parents=True, exist_ok=True)
    report_dir = artifact_paths.reports
    report_dir.mkdir(parents=True, exist_ok=True)
    log_file = artifact_paths.message_log
    log_file.touch(exist_ok=True)

    _wire_log_decorators(buffer, log_file, report_dir)

    layout = create_layout()

    with Live(layout, refresh_per_second=4):
        update_display(layout, buffer, stats_handler=stats_handler, start_time=start_time)

        buffer.add_message("System", f"Selected ticker: {selections['ticker']}")
        buffer.add_message("System", f"Analysis date: {selections['analysis_date']}")
        buffer.add_message(
            "System",
            f"Selected analysts: {', '.join(a.value for a in selections['analysts'])}",
        )
        update_display(layout, buffer, stats_handler=stats_handler, start_time=start_time)

        first_analyst = f"{selections['analysts'][0].value.capitalize()} Analyst"
        buffer.update_agent_status(first_analyst, "in_progress")
        update_display(layout, buffer, stats_handler=stats_handler, start_time=start_time)

        spinner_text = f"Analyzing {selections['ticker']} on {selections['analysis_date']}..."
        update_display(layout, buffer, spinner_text, stats_handler=stats_handler, start_time=start_time)

        init_agent_state = graph.propagator.create_initial_state(
            selections["ticker"], selections["analysis_date"]
        )
        args = graph.propagator.get_graph_args(callbacks=[stats_handler])

        trace = []
        for chunk in graph.graph.stream(init_agent_state, **args):
            _ingest_chunk_messages(buffer, chunk)
            update_analyst_statuses(buffer, chunk)

            if chunk.get("investment_debate_state"):
                _process_research_debate(buffer, chunk["investment_debate_state"])

            if chunk.get("trader_investment_plan"):
                buffer.update_report_section("trader_investment_plan", chunk["trader_investment_plan"])
                if buffer.agent_status.get("Trader") != "completed":
                    buffer.update_agent_status("Trader", "completed")
                    buffer.update_agent_status("Aggressive Analyst", "in_progress")

            if chunk.get("risk_debate_state"):
                _process_risk_debate(buffer, chunk["risk_debate_state"])

            update_display(layout, buffer, stats_handler=stats_handler, start_time=start_time)
            trace.append(chunk)

        final_state = trace[-1]
        decision = graph.process_signal(final_state["final_trade_decision"])

        for agent in buffer.agent_status:
            buffer.update_agent_status(agent, "completed")

        buffer.add_message("System", f"Completed analysis for {selections['analysis_date']}")

        for section in buffer.report_sections.keys():  # noqa: SIM118  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            if section in final_state:
                buffer.update_report_section(section, final_state[section])

        update_display(layout, buffer, stats_handler=stats_handler, start_time=start_time)

    run_completed_at = time.time()
    stats_snapshot = stats_handler.get_stats()
    cli_meta = {
        "run_id": cli_run_id,
        "run_started_at": start_time,
        "run_completed_at": run_completed_at,
        "duration_seconds": round(run_completed_at - start_time, 2),
        "llm_provider": config["llm_provider"],
        "deep_think_llm": config["deep_think_llm"],
        "quick_think_llm": config["quick_think_llm"],
        "analysts": selected_analyst_keys,
        "research_depth": config["max_debate_rounds"],
        "output_language": config.get("output_language"),
        "decision": decision,
        "source": "cli",
        **stats_snapshot,
    }
    state_log_path_str = _persist_state_log(graph, selections, final_state, config, cli_meta)
    _record_run_completed(
        cli_run_id, final_state, decision, run_completed_at,
        stats_snapshot, state_log_path_str, report_dir,
    )

    console.print("\n[bold cyan]Analysis Complete![/bold cyan]\n")
    _post_run_save_prompt(final_state, selections["ticker"], cli_run_id, run_meta=cli_meta)

    display_choice = typer.prompt("\nDisplay full report on screen?", default="Y").strip().upper()
    if display_choice in ("Y", "YES", ""):
        display_complete_report(final_state)
