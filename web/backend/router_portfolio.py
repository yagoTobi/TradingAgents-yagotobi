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
from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from .portfolio import build_portfolio_payload, resolve_account_web

router = APIRouter()
logger = logging.getLogger(__name__)

# Max wall-clock seconds to await a (blocking) portfolio build before returning
# 503. Module-level so tests can shrink it via monkeypatch instead of sleeping
# the full production budget. The >10s contract is preserved by the default.
PORTFOLIO_FETCH_TIMEOUT_S = 10.0


@router.get("/portfolio")
async def get_portfolio(request: Request, account_id: Optional[str] = None):
    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    resolved = resolve_account_web(account_id)
    try:
        payload = await asyncio.wait_for(
            loop.run_in_executor(executor, build_portfolio_payload, resolved, None),
            timeout=PORTFOLIO_FETCH_TIMEOUT_S,
        )
        return payload
    except asyncio.TimeoutError:
        logger.warning("portfolio fetch timed out")
        return JSONResponse(
            status_code=503, content={"detail": "portfolio fetch timed out"}
        )
    except Exception as e:
        logger.exception("portfolio fetch error: %s", e)
        return JSONResponse(
            status_code=200,
            content={
                "reconciled": False,
                "positions": [],
                "nav_eur": 0,
                "account_id": None,
            },
        )
