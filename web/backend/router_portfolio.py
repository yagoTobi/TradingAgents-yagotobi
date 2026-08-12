"""Portfolio router — GET /api/portfolio (cockpit-m2 T1).

The endpoint offloads the (synchronous, DB-touching) portfolio build to a
dedicated thread pool so the event loop is never blocked, and bounds it with
``asyncio.wait_for`` (Python 3.10-compatible; not ``asyncio.timeout``).

Failure contract:
  - build slower than ``PORTFOLIO_FETCH_TIMEOUT_S`` -> 503 (not 500)
  - any build error / unresolvable account          -> 200 empty payload
It never returns 500 for a missing account or ledger.
"""

from __future__ import annotations

import asyncio
import logging
from functools import partial

from fastapi import APIRouter, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from tradingagents.storage import ledger_store
from tradingagents.storage.artifacts import is_cloud_mode

from .portfolio import build_portfolio_payload, fetch_price_history, resolve_account_web
from .portfolio_closed_positions import (
    build_closed_positions_payload,
    empty_closed_positions_payload,
)
from .portfolio_instrument_transactions import (
    empty_instrument_transactions,
    fetch_instrument_transactions,
)
from .portfolio_models import (
    ClosedPositionsResponse,
    PortfolioResponse,
    PortfolioReturnsBatchRequest,
    PortfolioReturnsBatchResponse,
    PortfolioSubcategoriesResponse,
    PriceReturns,
)
from .portfolio_refresh import (
    is_refresh_available,
    refresh_job_store,
    run_portfolio_refresh_worker,
)
from .portfolio_returns import (
    compute_returns_batch,
    compute_returns_for_ticker,
    empty_returns,
    empty_returns_batch,
)

router = APIRouter()
logger = logging.getLogger(__name__)

# Max wall-clock seconds to await a (blocking) portfolio build before returning
# 503. Module-level so tests can shrink it via monkeypatch instead of sleeping
# the full production budget. The >10s contract is preserved by the default.
PORTFOLIO_FETCH_TIMEOUT_S = 10.0
# Closed-position reconstruction in the combined response is local-only and
# intentionally excludes price enrichment. Keep its budget short so historical
# ledger work can never delay the primary holdings response for ten seconds.
CLOSED_POSITIONS_SNAPSHOT_TIMEOUT_S = 2.0


async def _get_closed_positions_snapshot(
    loop: asyncio.AbstractEventLoop,
    executor,
    account_id: str | None,
) -> ClosedPositionsResponse:
    """Return the fast closed-position snapshot embedded in ``/portfolio``."""
    if is_cloud_mode():
        return ClosedPositionsResponse(available=False, reason="local-only")
    try:
        payload = await asyncio.wait_for(
            loop.run_in_executor(
                executor,
                partial(build_closed_positions_payload, account_id, enrich=False),
            ),
            timeout=CLOSED_POSITIONS_SNAPSHOT_TIMEOUT_S,
        )
        return ClosedPositionsResponse.model_validate(payload)
    except asyncio.TimeoutError:
        logger.warning("combined closed-positions snapshot timed out")
    except Exception as exc:
        logger.warning("combined closed-positions snapshot error: %s", exc)
    return ClosedPositionsResponse()


@router.get("/portfolio", response_model=PortfolioResponse)
async def get_portfolio(request: Request, account_id: str | None = None):
    """Return one canonical holdings + closed-position snapshot for an account."""
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    resolved = resolve_account_web(account_id)
    portfolio_future = asyncio.wait_for(
        loop.run_in_executor(executor, build_portfolio_payload, resolved, None),
        timeout=PORTFOLIO_FETCH_TIMEOUT_S,
    )
    closed_future = _get_closed_positions_snapshot(loop, executor, resolved)
    portfolio_result, closed_result = await asyncio.gather(
        portfolio_future,
        closed_future,
        return_exceptions=True,
    )

    if isinstance(portfolio_result, asyncio.TimeoutError):
        logger.warning("portfolio fetch timed out")
        return JSONResponse(
            status_code=503, content={"detail": "portfolio fetch timed out"}
        )
    if isinstance(portfolio_result, BaseException):
        logger.exception(
            "portfolio fetch error",
            exc_info=(
                type(portfolio_result),
                portfolio_result,
                portfolio_result.__traceback__,
            ),
        )
        portfolio_result = {}

    if isinstance(closed_result, BaseException):
        logger.warning("combined closed-positions snapshot failed: %s", closed_result)
        closed_result = ClosedPositionsResponse()

    return PortfolioResponse.model_validate(
        {
            **portfolio_result,
            "closed_history": closed_result,
        }
    )


# ── Flex refresh (cockpit-m2 T9) ─────────────────────────────────────────────
# Static /portfolio/refresh paths only; no /portfolio/{param} wildcard exists in
# this file, so route ordering can never shadow them.


@router.get("/portfolio/refresh")
async def get_refresh_availability():
    """Report whether Flex refresh is configured. Never 500/404; the reason is token-free."""
    available, reason = is_refresh_available()
    return {"available": available, "reason": reason}


@router.post("/portfolio/refresh")
async def trigger_portfolio_refresh(request: Request, account_id: str | None = None):
    """Queue a background Flex pull → snapshot → reconcile. Returns 200 {available:false} when unconfigured."""
    available, reason = is_refresh_available()
    if not available:
        return JSONResponse(
            status_code=200, content={"available": False, "reason": reason}
        )

    resolved_account = resolve_account_web(account_id)
    job = refresh_job_store.create()

    executor = request.app.state.portfolio_executor
    as_of_defaults_to_today = None
    executor.submit(
        run_portfolio_refresh_worker,
        job.job_id,
        refresh_job_store,
        resolved_account,
        as_of_defaults_to_today,
    )

    return {"job_id": job.job_id, "status": job.status, "available": True}


@router.get("/portfolio/refresh/{job_id}")
async def get_refresh_status(job_id: str):
    """Poll a refresh job's status; 404 if the job_id is unknown."""
    job = refresh_job_store.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="Refresh job not found")
    return {
        "job_id": job.job_id,
        "status": job.status,
        "error": job.error,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
    }


@router.get("/portfolio/history")
async def get_portfolio_history(
    request: Request,
    ticker: str,
    from_: str | None = Query(None, alias="from"),
    isin: str | None = Query(None),
):
    """Return the price history for one instrument since ``from``; empty on timeout or error."""
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    try:
        points = await asyncio.wait_for(
            loop.run_in_executor(executor, fetch_price_history, ticker, from_, isin),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except asyncio.TimeoutError:
        points = []
    except Exception as e:
        logger.warning("history endpoint error: %s", e)
        points = []
    return {"ticker": ticker, "from": from_, "points": points}


@router.get("/portfolio/returns", response_model=PriceReturns)
async def get_portfolio_returns(
    request: Request,
    ticker: str,
    isin: str | None = Query(None),
):
    """Trailing INSTRUMENT PRICE returns (5D..5Y) for one holding.

    All eight windows come from ONE up-to-5Y history fetch, offloaded to the
    portfolio executor and bounded by ``PORTFOLIO_FETCH_TIMEOUT_S`` (same
    non-blocking pattern as ``/portfolio/history``). Never 500: a timeout or any
    error degrades to the all-``null`` shape. These are price performance of the
    instrument, NOT the user's lot-adjusted P&L.
    """
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(executor, compute_returns_for_ticker, ticker, isin),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except asyncio.TimeoutError:
        return empty_returns(ticker)
    except Exception as e:
        logger.warning("returns endpoint error: %s", e)
        return empty_returns(ticker)


@router.post("/portfolio/returns/batch", response_model=PortfolioReturnsBatchResponse)
async def get_portfolio_returns_batch(
    request: Request,
    body: PortfolioReturnsBatchRequest,
):
    """Return keyed trailing price windows for a portfolio in one request.

    The blocking batch helper uses a bounded worker pool and isolates failures
    per instrument. The endpoint itself follows the same timeout contract as
    the single-instrument route and never returns 500.
    """
    if len(body.instruments) > 100:
        raise HTTPException(status_code=400, detail="At most 100 instruments are allowed")

    instruments = [
        {"key": item.key, "ticker": item.ticker, "isin": item.isin}
        for item in body.instruments
    ]
    if not instruments:
        return {"items": []}

    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(executor, compute_returns_batch, instruments),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except asyncio.TimeoutError:
        return empty_returns_batch(instruments)
    except Exception as e:
        logger.warning("batch returns endpoint error: %s", e)
        return empty_returns_batch(instruments)


# ── Subcategory taxonomy (T4) ─────────────────────────────────────────────────
class _SubcatCreate(BaseModel):
    label: str
    color_hex: str


class _SubcatUpdate(BaseModel):
    label: str | None = None
    color_hex: str | None = None
    sort_order: int | None = None


class _AssignBody(BaseModel):
    subcategory_id: int


@router.get("/portfolio/subcategories", response_model=PortfolioSubcategoriesResponse)
async def list_portfolio_subcategories(request: Request):
    """Return all subcategory buckets ordered by sort_order."""
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor

    def _read():
        with ledger_store.open_db() as conn:
            return ledger_store.list_subcategories(conn)

    try:
        buckets = await asyncio.wait_for(
            loop.run_in_executor(executor, _read),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("list_subcategories error: %s", e)
        buckets = []
    return {"subcategories": buckets}


@router.put("/portfolio/holdings/{instrument_key:path}/subcategory")
async def assign_holding_subcategory(instrument_key: str, body: _AssignBody, request: Request):
    """Assign a holding to a subcategory (sets source='user'). 404 if bucket unknown."""
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor

    def _write():
        with ledger_store.open_db() as conn:
            bucket = ledger_store.get_subcategory(conn, body.subcategory_id)
            if bucket is None:
                return None
            ledger_store.set_instrument_subcategory(conn, instrument_key, body.subcategory_id, "user")
            return True

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(executor, _write),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("assign_holding error: %s", e)
        raise HTTPException(status_code=500, detail="Assignment failed") from e

    if result is None:
        raise HTTPException(status_code=404, detail=f"Subcategory id={body.subcategory_id} not found")
    return {"ok": True}


@router.post("/portfolio/subcategories")
async def create_portfolio_subcategory(body: _SubcatCreate, request: Request):
    """Create a new user bucket. 409 if the label already exists."""
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor

    def _write():
        with ledger_store.open_db() as conn:
            if ledger_store.get_subcategory_by_label(conn, body.label) is not None:
                return "dup"
            return ledger_store.create_subcategory(conn, body.label, body.color_hex)

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(executor, _write),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("create_subcategory error: %s", e)
        raise HTTPException(status_code=500, detail="Create failed") from e

    if result == "dup":
        raise HTTPException(status_code=409, detail=f"Label '{body.label}' already exists")
    return result


@router.patch("/portfolio/subcategories/{subcategory_id}")
async def update_portfolio_subcategory(subcategory_id: int, body: _SubcatUpdate, request: Request):
    """Rename / recolor / reorder a bucket. 404 if not found. 409 if new label duplicates."""
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor

    def _write():
        with ledger_store.open_db() as conn:
            existing = ledger_store.get_subcategory(conn, subcategory_id)
            if existing is None:
                return "notfound"
            if body.label is not None and body.label != existing["label"]:
                dup = ledger_store.get_subcategory_by_label(conn, body.label)
                if dup is not None:
                    return "dup"
            return ledger_store.update_subcategory(
                conn, subcategory_id,
                label=body.label, color_hex=body.color_hex, sort_order=body.sort_order
            )

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(executor, _write),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("update_subcategory error: %s", e)
        raise HTTPException(status_code=500, detail="Update failed") from e

    if result == "notfound":
        raise HTTPException(status_code=404, detail=f"Subcategory id={subcategory_id} not found")
    if result == "dup":
        raise HTTPException(status_code=409, detail=f"Label '{body.label}' already exists")
    return result


@router.delete("/portfolio/subcategories/{subcategory_id}")
async def delete_portfolio_subcategory(subcategory_id: int, request: Request):
    """Delete a bucket; holdings are reassigned to Unassigned. 400 if not deletable."""
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor

    def _write():
        with ledger_store.open_db() as conn:
            bucket = ledger_store.get_subcategory(conn, subcategory_id)
            if bucket is None:
                return "notfound"
            if not bucket["deletable"]:
                return "nodelete"
            ledger_store.delete_subcategory(conn, subcategory_id)
            return "ok"

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(executor, _write),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("delete_subcategory error: %s", e)
        raise HTTPException(status_code=500, detail="Delete failed") from e

    if result == "notfound":
        raise HTTPException(status_code=404, detail=f"Subcategory id={subcategory_id} not found")
    if result == "nodelete":
        raise HTTPException(status_code=400, detail="This subcategory cannot be deleted")
    return {"ok": True}


# ── Closed positions (T27) ───────────────────────────────────────────────────


@router.get("/portfolio/closed-positions", response_model=ClosedPositionsResponse)
async def get_closed_positions(request: Request, account_id: str | None = None):
    """Closed-position history (FIFO, management view). Local-only — 200 {available:false} in cloud."""
    if is_cloud_mode():
        return ClosedPositionsResponse(available=False, reason="local-only")
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    resolved = resolve_account_web(account_id)
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(executor, build_closed_positions_payload, resolved),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except asyncio.TimeoutError:
        logger.warning("closed-positions fetch timed out")
        return JSONResponse(
            status_code=503, content={"detail": "closed-positions fetch timed out"}
        )
    except Exception as e:
        logger.warning("closed-positions fetch error: %s", e)
        return empty_closed_positions_payload()


# ── Instrument transaction history (T24) ─────────────────────────────────────


@router.get("/portfolio/instrument/{instrument_key:path}/transactions")
async def get_instrument_transactions(
    instrument_key: str,
    request: Request,
    account_id: str | None = None,
):
    """Trades + corporate actions for one instrument, from the ledger (T24).

    instrument_key is ISIN (e.g. ``US0378331005``) or ``SYM:<symbol>``.
    Returns the empty shape on timeout/error — never 500/503 for a missing
    or unknown instrument.  Cash flows are account-level in this schema
    (no per-instrument FK) and are not included.
    """
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    resolved = resolve_account_web(account_id)
    try:
        return await asyncio.wait_for(
            loop.run_in_executor(
                executor,
                fetch_instrument_transactions,
                instrument_key,
                resolved,
            ),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
    except asyncio.TimeoutError:
        logger.warning("instrument transactions timed out for %r", instrument_key)
        return empty_instrument_transactions(instrument_key)
    except Exception as e:
        logger.warning("instrument transactions error: %s", e)
        return empty_instrument_transactions(instrument_key)
