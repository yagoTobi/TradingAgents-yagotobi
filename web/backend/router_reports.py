"""Reports router — backed by the configured analysis store.

Endpoints:

- ``GET /api/reports`` — list with optional filters
- ``GET /api/reports/{run_id}`` — fetch by storage run_id
- ``GET /api/reports/{run_id}/card`` — structured PortfolioDecision card
- ``GET /api/reports/by-key/{ticker}/{trade_date}`` — back-compat with the
  current frontend URL pattern; returns the most recent run for that key

Cloud mode (``TRADINGAGENTS_STORAGE=cloud``) stores ``reports_dir`` as an
``s3://`` URI. Card / state log fetches return presigned redirects so the
frontend pulls bytes direct from S3.
"""

from __future__ import annotations

import json
from pathlib import Path

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import RedirectResponse

from tradingagents.storage.artifacts import is_cloud_mode, presign_artifact
from tradingagents.storage.store import get_store

from .analysis_models import ReportEnvelope, ReportListResponse

router = APIRouter()


def _is_s3(path_str: str | None) -> bool:
    return bool(path_str and path_str.startswith("s3://"))


def _safe_load_state_log(path_str: str | None) -> dict | None:
    """Return parsed JSON state log or ``None`` if path missing/unreadable.

    Skips S3 URIs — frontend must request the presigned variant for those.
    """
    if not path_str or _is_s3(path_str):
        return None
    p = Path(path_str)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _row_to_summary(row: dict) -> dict:
    """Shape a DB/Dynamo row for the listing payload (small)."""
    return {
        "run_id": row["run_id"],
        "ticker": row["ticker"],
        "trade_date": row["trade_date"],
        "started_at": row.get("started_at"),
        "completed_at": row.get("completed_at"),
        "duration_seconds": row.get("duration_seconds"),
        "status": row.get("status"),
        "decision": row.get("rating_raw"),
        "decision_bucket": row.get("decision_bucket"),
        "price_target": row.get("price_target"),
        "horizon_days_min": row.get("horizon_days_min"),
        "horizon_days_max": row.get("horizon_days_max"),
        "horizon_raw": row.get("horizon_raw"),
        "llm_provider": row.get("llm_provider"),
        "deep_think_llm": row.get("deep_think_llm"),
        "quick_think_llm": row.get("quick_think_llm"),
        "llm_calls": row.get("llm_calls"),
        "tool_calls": row.get("tool_calls"),
        "tokens_in": row.get("tokens_in"),
        "tokens_out": row.get("tokens_out"),
        "cost_usd": row.get("cost_usd"),
        "source": row.get("source"),
        "return_pct": row.get("return_pct"),
        "alpha_vs_market": row.get("alpha_vs_market"),
        "alpha_vs_sector": row.get("alpha_vs_sector"),
        "was_correct": row.get("was_correct"),
        "modified_at": row.get("completed_at") or row.get("started_at"),
    }


@router.get("/reports", response_model=ReportListResponse)
async def list_reports(
    ticker: str | None = None,
    decision: str | None = Query(
        None, description="Bucket filter: BUY|OVERWEIGHT|HOLD|UNDERWEIGHT|SELL"
    ),
    from_date: str | None = Query(None, description="trade_date >= (YYYY-MM-DD)"),
    to_date: str | None = Query(None, description="trade_date <= (YYYY-MM-DD)"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """List past analyses, newest first, with optional filters."""
    rows = get_store().list_runs(
        ticker=ticker,
        decision_bucket=decision,
        from_date=from_date,
        to_date=to_date,
        limit=limit,
        offset=offset,
    )
    return {"reports": [_row_to_summary(r) for r in rows]}


@router.get("/reports/by-key/{ticker}/{trade_date}", response_model=ReportEnvelope)
async def get_report_by_key(ticker: str, trade_date: str):
    """Resolve the most recent run for ``(ticker, trade_date)``, then return it.

    Used by the existing ``/report/:ticker/:tradeDate`` frontend route, which
    predates run_ids.
    """
    row = get_store().get_run_by_key(ticker, trade_date)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    state = _safe_load_state_log(row.get("state_log_path"))
    return {
        "run_id": row["run_id"],
        "ticker": row["ticker"],
        "trade_date": row["trade_date"],
        "summary": _row_to_summary(row),
        "state": state,
    }


@router.get("/reports/{run_id}/card")
async def get_report_card(run_id: str):
    """Return the structured ``card.json`` for a stored run.

    Local mode: read card from filesystem.
    Cloud mode: 307 redirect to a presigned S3 GET URL so the browser fetches
    direct (skips backend bandwidth).
    Returns 404 when the run exists but has no card (e.g. PM ran in
    free-text fallback mode, or this is a backfilled pre-Phase-A run).
    """
    row = get_store().get_run(run_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    reports_dir = row.get("reports_dir")
    if not reports_dir:
        raise HTTPException(status_code=404, detail="Card not available")

    if _is_s3(reports_dir):
        # Layout: s3://bucket/runs/{run_id}/reports/5_portfolio/card.json
        card_uri = reports_dir.rstrip("/") + "/reports/5_portfolio/card.json"
        try:
            return RedirectResponse(url=presign_artifact(card_uri), status_code=307)
        except Exception as e:
            raise HTTPException(status_code=500, detail=f"Card presign failed: {e}")  # noqa: B904  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md

    card_path = Path(reports_dir) / "5_portfolio" / "card.json"
    if not card_path.exists():
        raise HTTPException(status_code=404, detail="Card not available")
    try:
        return json.loads(card_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise HTTPException(status_code=500, detail=f"Card unreadable: {e}")  # noqa: B904  # fork-owned lint debt; see docs/MAINTAINABILITY-AUDIT.md


@router.get("/reports/{run_id}", response_model=ReportEnvelope)
async def get_report_by_id(run_id: str):
    """Return the full state log + summary fields for a stored run.

    Cloud mode: state log lives on S3 under ``runs/{run_id}/...``; the
    response includes a ``state_url`` presigned URL instead of inlining JSON.
    """
    row = get_store().get_run(run_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")

    state: dict | None = None
    state_url: str | None = None
    state_log_path = row.get("state_log_path")
    reports_dir = row.get("reports_dir")

    if is_cloud_mode() and _is_s3(reports_dir):
        # state_log_path was captured with the local path the worker wrote to;
        # the worker mirrors it to s3://bucket/runs/{run_id}/state.json.
        try:
            state_url = presign_artifact(reports_dir.rstrip("/") + "/state.json")
        except Exception:
            state_url = None
    else:
        state = _safe_load_state_log(state_log_path)

    return {
        "run_id": row["run_id"],
        "ticker": row["ticker"],
        "trade_date": row["trade_date"],
        "summary": _row_to_summary(row),
        "state": state,
        "state_url": state_url,
    }
