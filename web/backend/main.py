from __future__ import annotations

import asyncio
import contextlib
import os
import traceback
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse as FastAPIJSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from tradingagents.storage.store import get_store

from .job_manager import job_manager
from .models import ERROR_RESPONSES
from .portfolio_scheduler import start_scheduled_refresh
from .router_analysis import router as analysis_router
from .router_config import router as config_router
from .router_digest import router as digest_router
from .router_jobs import router as jobs_router
from .router_portfolio import router as portfolio_router
from .router_portfolio_analytics import router as portfolio_analytics_router
from .router_reports import router as reports_router
from .router_superinvestors import router as superinvestors_router
from .router_sven_carlin import router as sven_carlin_router
from .router_watchlist import router as watchlist_router

executor = ThreadPoolExecutor(max_workers=3)
# Dedicated pool: portfolio fetches must not queue behind long analysis graphs.
_portfolio_executor = ThreadPoolExecutor(max_workers=2)
_digest_executor = ThreadPoolExecutor(max_workers=2)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """FastAPI lifespan: reconcile orphaned runs and start the scheduled refresh on startup; tear them down on shutdown."""
    app.state.portfolio_executor = _portfolio_executor
    app.state.digest_executor = _digest_executor

    # At startup the in-memory JobManager is empty, so any DB row still marked
    # running/queued was left behind by a dead prior process -> interrupt it.
    try:
        live_ids = {job.job_id for job in job_manager.list_jobs()}
        interrupted = get_store().reconcile_orphaned_runs(live_job_ids=live_ids)
        if interrupted:
            print(f"[startup] reconciled {interrupted} orphaned run(s) -> interrupted")
    except Exception:
        traceback.print_exc()

    scheduler_task = start_scheduled_refresh(app)

    yield
    if scheduler_task is not None:
        scheduler_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await scheduler_task
    executor.shutdown(wait=False)
    _portfolio_executor.shutdown(wait=False)
    _digest_executor.shutdown(wait=False)


app = FastAPI(title="TradingAgents Web API", lifespan=lifespan)

_DEFAULT_ORIGINS = "http://localhost:5173,http://localhost:5174,http://localhost:4173"
_allowed_origins = os.environ.get("ALLOWED_ORIGINS", _DEFAULT_ORIGINS).split(",")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in _allowed_origins if o.strip()],
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException):
    """Render an :class:`HTTPException` as the standard ``{"detail", "code"}`` error envelope."""
    return FastAPIJSONResponse(
        status_code=exc.status_code,
        content={"detail": str(exc.detail), "code": None},
    )


@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    """Render any uncaught exception as a 500 in the standard error envelope, leaking no internals."""
    return FastAPIJSONResponse(
        status_code=500,
        content={"detail": "Internal server error", "code": None},
    )


# analysis_router's SSE route must stay untouched; its errors are documented per-route in router_analysis.py.
app.include_router(analysis_router, prefix="/api")
app.include_router(jobs_router, prefix="/api", responses=ERROR_RESPONSES)
app.include_router(config_router, prefix="/api", responses=ERROR_RESPONSES)
app.include_router(digest_router, prefix="/api", responses=ERROR_RESPONSES)
app.include_router(reports_router, prefix="/api", responses=ERROR_RESPONSES)
app.include_router(portfolio_router, prefix="/api", responses=ERROR_RESPONSES)
app.include_router(portfolio_analytics_router, prefix="/api", responses=ERROR_RESPONSES)
app.include_router(sven_carlin_router, prefix="/api", responses=ERROR_RESPONSES)
app.include_router(superinvestors_router, prefix="/api", responses=ERROR_RESPONSES)
app.include_router(watchlist_router, prefix="/api", responses=ERROR_RESPONSES)


@app.get("/api/health")
async def health() -> dict:
    """Liveness probe: always returns ``{"status": "ok"}``."""
    return {"status": "ok"}


def start():
    """Console-script entry point: launch the uvicorn server (reload scoped to source dirs)."""
    import os

    import uvicorn

    # reload watches CWD by default. Lazy imports during a run write .pyc files
    # into __pycache__/ which trip the watcher and kill in-flight SSE streams
    # mid-analysis (browser sees CORS-null, connection dropped). Scope the
    # watcher to source dirs and exclude pyc/cache noise.
    reload_enabled = os.environ.get("TRADINGAGENTS_WEB_RELOAD", "1") == "1"
    uvicorn.run(
        "web.backend.main:app",
        host="127.0.0.1",
        port=8000,
        reload=reload_enabled,
        reload_dirs=["web/backend", "tradingagents", "cli"] if reload_enabled else None,
        reload_includes=["*.py"] if reload_enabled else None,
        reload_excludes=["__pycache__/*", "*.pyc", "*.pyo"] if reload_enabled else None,
    )


if __name__ == "__main__":
    start()
