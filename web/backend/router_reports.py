"""Reports router — backed by the SQLite analysis index.

Endpoints:

- ``GET /api/reports`` — list with optional filters
- ``GET /api/reports/{run_id}`` — fetch by storage run_id
- ``GET /api/reports/by-key/{ticker}/{trade_date}`` — back-compat with the
  current frontend URL pattern; returns the most recent run for that key
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, HTTPException, Query

from tradingagents.storage.analysis_store import (
    get_run,
    get_run_by_key,
    list_runs,
    open_db,
)

router = APIRouter()


def _safe_load_state_log(path_str: Optional[str]) -> Optional[dict]:
    """Return parsed JSON state log or ``None`` if path missing/unreadable."""
    if not path_str:
        return None
    p = Path(path_str)
    if not p.exists():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _row_to_summary(row: dict) -> dict:
    """Shape a DB row for the listing payload (small)."""
    return {
        "run_id": row["run_id"],
        "ticker": row["ticker"],
        "trade_date": row["trade_date"],
        "started_at": row["started_at"],
        "completed_at": row["completed_at"],
        "duration_seconds": row["duration_seconds"],
        "status": row["status"],
        "decision": row["rating_raw"],
        "decision_bucket": row["decision_bucket"],
        "price_target": row["price_target"],
        "horizon_days_min": row["horizon_days_min"],
        "horizon_days_max": row["horizon_days_max"],
        "horizon_raw": row["horizon_raw"],
        "llm_provider": row["llm_provider"],
        "deep_think_llm": row["deep_think_llm"],
        "quick_think_llm": row["quick_think_llm"],
        "llm_calls": row["llm_calls"],
        "tool_calls": row["tool_calls"],
        "tokens_in": row["tokens_in"],
        "tokens_out": row["tokens_out"],
        "cost_usd": row["cost_usd"] if "cost_usd" in row.keys() else None,
        "source": row["source"],
        # outcome columns (NULL when not yet evaluated)
        "return_pct": row.get("return_pct"),
        "alpha_vs_market": row.get("alpha_vs_market"),
        "alpha_vs_sector": row.get("alpha_vs_sector"),
        "was_correct": row.get("was_correct"),
        # back-compat for existing frontend that reads `modified_at`
        "modified_at": row["completed_at"] or row["started_at"],
    }


@router.get("/reports")
async def list_reports(
    ticker: Optional[str] = None,
    decision: Optional[str] = Query(
        None, description="Bucket filter: BUY|OVERWEIGHT|HOLD|UNDERWEIGHT|SELL"
    ),
    from_date: Optional[str] = Query(None, description="trade_date >= (YYYY-MM-DD)"),
    to_date: Optional[str] = Query(None, description="trade_date <= (YYYY-MM-DD)"),
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    """List past analyses, newest first, with optional filters."""
    with open_db() as conn:
        rows = list_runs(
            conn,
            ticker=ticker,
            decision_bucket=decision,
            from_date=from_date,
            to_date=to_date,
            limit=limit,
            offset=offset,
        )
    return {"reports": [_row_to_summary(r) for r in rows]}


@router.get("/reports/by-key/{ticker}/{trade_date}")
async def get_report_by_key(ticker: str, trade_date: str):
    """Resolve the most recent run for ``(ticker, trade_date)``, then return it.

    Used by the existing ``/report/:ticker/:tradeDate`` frontend route, which
    predates run_ids.
    """
    with open_db() as conn:
        row = get_run_by_key(conn, ticker, trade_date)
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

    Card lives at ``{reports_dir}/5_portfolio/card.json``. Returns 404 when
    the run exists but has no card (e.g. PM ran in free-text fallback mode,
    or this is a backfilled pre-Phase-A run).
    """
    with open_db() as conn:
        row = get_run(conn, run_id)
    if not row:
        raise HTTPException(status_code=404, detail="Report not found")
    reports_dir = row.get("reports_dir")
    if not reports_dir:
        raise HTTPException(status_code=404, detail="Card not available")
    card_path = Path(reports_dir) / "5_portfolio" / "card.json"
    if not card_path.exists():
        raise HTTPException(status_code=404, detail="Card not available")
    try:
        return json.loads(card_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise HTTPException(status_code=500, detail=f"Card unreadable: {e}")


@router.get("/reports/{run_id}")
async def get_report_by_id(run_id: str):
    """Return the full state log + summary fields for a stored run."""
    with open_db() as conn:
        row = get_run(conn, run_id)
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
