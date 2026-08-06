"""Background worker that runs TradingAgentsGraph.graph.stream() in a thread."""

from __future__ import annotations

import json
import time
import traceback
from pathlib import Path

from pydantic import ValidationError

from cli.buffer import MessageBuffer
from cli.stats_handler import StatsCallbackHandler
from tradingagents.agents.schemas import PortfolioDecision, render_card
from tradingagents.default_config import DEFAULT_CONFIG
from tradingagents.graph.trading_graph import TradingAgentsGraph
from tradingagents.storage.analysis_store import make_run_id
from tradingagents.storage.artifacts import (
    is_cloud_mode,
    upload_file,
    upload_run_directory,
)
from tradingagents.storage.parsing import (
    extract_decision,
    parse_horizon,
    parse_price_target,
)
from tradingagents.storage.store import get_store

from .job_manager import Job, job_manager
from .progress_snapshot import ProgressSnapshotter
from .sse_handler import TEAM_MAP, WebSSECallback, translate_chunk_to_events


def run_analysis_worker(job: Job) -> None:
    """Run one analysis graph to completion in a worker thread: stream events to SSE, persist the run, and upload artifacts."""
    callback = WebSSECallback(job, provider=job.request.llm_provider)
    stats_handler = StatsCallbackHandler(provider=job.request.llm_provider)

    try:
        job.status = "running"
        run_started_at = time.time()
        run_id = make_run_id(job.request.ticker, job.request.analysis_date, run_started_at)
        job.run_id = run_id

        store = get_store()

        # Index the run as 'running' immediately so the listing UI shows it
        # while the analysis is in progress.
        try:
            store.record_run_started(
                run_id=run_id,
                ticker=job.request.ticker,
                trade_date=job.request.analysis_date,
                started_at=run_started_at,
                job_id=job.job_id,
                source="web",
                llm_provider=job.request.llm_provider,
                deep_think_llm=job.request.deep_think_llm,
                quick_think_llm=job.request.quick_think_llm,
                analysts=list(job.request.analysts),
                research_depth=job.request.max_debate_rounds,
                output_language=job.request.output_language,
            )
        except Exception:
            traceback.print_exc()

        config = {**DEFAULT_CONFIG}
        req = job.request
        config["llm_provider"] = req.llm_provider
        config["deep_think_llm"] = req.deep_think_llm
        config["quick_think_llm"] = req.quick_think_llm
        config["max_debate_rounds"] = req.max_debate_rounds
        config["max_risk_discuss_rounds"] = req.max_risk_discuss_rounds
        config["output_language"] = req.output_language
        config["checkpoint_enabled"] = req.checkpoint_enabled
        if req.backend_url:
            config["backend_url"] = req.backend_url

        graph = TradingAgentsGraph(
            selected_analysts=list(req.analysts),
            config=config,
            callbacks=[callback, stats_handler],
        )

        buffer = MessageBuffer()
        buffer.init_for_analysis(list(req.analysts))

        # Reassigning callback._emit (not subclassing) intercepts BOTH the
        # worker's emits and the callback's own internal self._emit calls, so
        # every SSE event feeds the progress mirror in one place.
        snapshotter = ProgressSnapshotter(
            list(req.analysts), req.ticker, req.analysis_date, job.job_id
        )
        _orig_emit = callback._emit

        def _emit_with_snapshot(event: dict) -> None:
            _orig_emit(event)
            high_value = snapshotter.observe(event)
            snapshotter.maybe_write(store, run_id, force=high_value)

        callback._emit = _emit_with_snapshot

        # Emit initial pending status for all agents
        for agent, status in buffer.agent_status.items():
            team = TEAM_MAP.get(agent, "Unknown")
            callback._emit({
                "type": "agent_status",
                "payload": {"agent": agent, "team": team, "status": status},
            })

        prev_statuses = dict(buffer.agent_status)
        debate_tracker: dict = {}

        init_state = graph.propagator.create_initial_state(req.ticker, req.analysis_date)
        args = graph.propagator.get_graph_args(callbacks=[callback])

        trace = []
        start_time = time.time()

        for chunk in graph.graph.stream(init_state, **args):
            if job.cancelled:
                callback._emit({"type": "error", "payload": {"message": "Analysis cancelled by user"}})
                job_manager.fail_job(job.job_id, "cancelled")
                try:
                    store.record_run_failed(run_id=run_id, failed_at=time.time(), status="cancelled")
                except Exception:
                    traceback.print_exc()
                return
            events = translate_chunk_to_events(
                chunk,
                buffer,
                list(req.analysts),
                prev_statuses,
                debate_tracker,
                max_debate_rounds=req.max_debate_rounds,
                max_risk_discuss_rounds=req.max_risk_discuss_rounds,
            )
            for e in events:
                callback._emit(e)
            callback._emit({
                "type": "stats_update",
                "payload": {"elapsed_seconds": round(time.time() - start_time, 1)},
            })
            trace.append(chunk)

        if not trace:
            raise RuntimeError("Graph produced no output chunks")

        final_state = trace[-1]
        decision = graph.process_signal(final_state["final_trade_decision"])

        # Persist final state JSON for the saved-reports viewer.
        run_completed_at = time.time()
        stats_snapshot = stats_handler.get_stats()
        meta = {
            "run_id": run_id,
            "run_started_at": run_started_at,
            "run_completed_at": run_completed_at,
            "duration_seconds": round(run_completed_at - run_started_at, 2),
            "llm_provider": req.llm_provider,
            "deep_think_llm": req.deep_think_llm,
            "quick_think_llm": req.quick_think_llm,
            "analysts": list(req.analysts),
            "research_depth": req.max_debate_rounds,
            "output_language": req.output_language,
            "decision": decision,
            "job_id": job.job_id,
            "source": "web",
            **stats_snapshot,
        }
        state_log_path_str = None
        try:
            graph._log_state(req.analysis_date, final_state, ticker=req.ticker, meta=meta)
            # Reconstruct the path the graph wrote to so the DB can pin it.
            state_log_path_str = str(
                Path(graph.config["results_dir"]).expanduser()
                / req.ticker
                / "TradingAgentsStrategy_logs"
                / f"full_states_log_{req.analysis_date}.json"
            )
        except Exception as log_err:
            traceback.print_exc()
            callback._emit({
                "type": "message",
                "payload": {
                    "timestamp": time.strftime("%H:%M:%S"),
                    "msg_type": "System",
                    "content": f"Warning: state log not written ({type(log_err).__name__}: {log_err})",
                },
            })

        # Index the completed run.
        try:
            final_decision_text = final_state.get("final_trade_decision") or ""
            rating_raw, decision_bucket = extract_decision(final_decision_text)
            if not rating_raw:
                rating_raw, decision_bucket = decision, (decision or "").upper() or None
            price_target = parse_price_target(final_decision_text)
            h_min, h_max, h_raw = parse_horizon(final_decision_text)
            reports_dir = (
                Path(graph.config["results_dir"]).expanduser()
                / req.ticker
                / req.analysis_date
                / "reports"
            )

            # Project structured PortfolioDecision into card.json next to the
            # other report artifacts. No-op when the PM ran in free-text
            # fallback mode (``portfolio_decision`` absent from state).
            raw_decision = final_state.get("portfolio_decision")
            if raw_decision:
                try:
                    decision_obj = PortfolioDecision.model_validate(raw_decision)
                    portfolio_dir = reports_dir / "5_portfolio"
                    portfolio_dir.mkdir(parents=True, exist_ok=True)
                    card = render_card(
                        decision_obj,
                        ticker=req.ticker,
                        trade_date=req.analysis_date,
                        run_id=run_id,
                        provider=req.llm_provider,
                        model_deep=req.deep_think_llm,
                        model_quick=req.quick_think_llm,
                        final_trade_decision_md=final_state.get("final_trade_decision") or "",
                        report_uri=str(reports_dir.resolve()),
                        tokens_total=stats_snapshot.get("tokens_in", 0)
                        + stats_snapshot.get("tokens_out", 0),
                        cost_usd=float(stats_snapshot.get("cost_usd", 0.0)) or None,
                        duration_seconds=round(run_completed_at - run_started_at, 2),
                    )
                    (portfolio_dir / "card.json").write_text(
                        json.dumps(card, indent=2, ensure_ascii=False),
                        encoding="utf-8",
                    )
                except (ValidationError, OSError):
                    traceback.print_exc()

            # Mirror artifacts to S3 in cloud mode; reports_dir becomes s3://.
            # Layout under s3://bucket/runs/{run_id}/:
            #   reports/5_portfolio/card.json (+ analyst markdown)
            #   state.json
            persisted_reports_dir: str | None = None
            if reports_dir.exists():
                if is_cloud_mode():
                    try:
                        upload_run_directory(reports_dir, run_id, key_prefix="reports/")
                        if state_log_path_str:
                            state_local = Path(state_log_path_str)
                            if state_local.exists():
                                upload_file(state_local, run_id, "state.json")
                        import os as _os
                        bucket = _os.environ.get("TRADINGAGENTS_S3_BUCKET")
                        persisted_reports_dir = (
                            f"s3://{bucket}/runs/{run_id}/" if bucket else str(reports_dir)
                        )
                    except Exception:
                        traceback.print_exc()
                        persisted_reports_dir = str(reports_dir)
                else:
                    persisted_reports_dir = str(reports_dir)

            store.record_run_completed(
                run_id=run_id,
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
                cost_usd=float(stats_snapshot.get("cost_usd", 0.0)),
                state_log_path=state_log_path_str,
                reports_dir=persisted_reports_dir,
                pretty_report_dir=None,
                state_summary=None,
            )
        except Exception:
            traceback.print_exc()

        # Mark all remaining agents completed and emit final report sections
        for agent in buffer.agent_status:
            if buffer.agent_status[agent] != "completed":
                buffer.update_agent_status(agent, "completed")
                team = TEAM_MAP.get(agent, "Unknown")
                callback._emit({
                    "type": "agent_status",
                    "payload": {"agent": agent, "team": team, "status": "completed"},
                })

        for section in buffer.report_sections.keys():  # noqa: SIM118  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md
            if section in final_state and final_state[section]:
                callback._emit({
                    "type": "report_update",
                    "payload": {
                        "section": section,
                        "title": section,
                        "content": final_state[section],
                        "is_final": True,
                    },
                })

        callback._emit({
            "type": "analysis_complete",
            "payload": {"decision": decision},
        })
        job_manager.complete_job(job.job_id, decision)

    except Exception as e:
        traceback.print_exc()
        err = f"{type(e).__name__}: {e}"
        callback._emit({"type": "error", "payload": {"message": err}})
        job_manager.fail_job(job.job_id, err)
        if job.run_id:
            try:
                get_store().record_run_failed(run_id=job.run_id, failed_at=time.time(), status="error")
            except Exception:
                traceback.print_exc()

    finally:
        callback._emit({"type": "stream_end", "payload": {}})
