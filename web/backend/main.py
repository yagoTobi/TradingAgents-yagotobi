from __future__ import annotations
from contextlib import asynccontextmanager
from concurrent.futures import ThreadPoolExecutor

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .router_analysis import router as analysis_router
from .router_jobs import router as jobs_router
from .router_config import router as config_router
from .router_reports import router as reports_router

executor = ThreadPoolExecutor(max_workers=3)


@asynccontextmanager
async def lifespan(app: FastAPI):
    yield
    executor.shutdown(wait=False)


app = FastAPI(title="TradingAgents Web API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
)

app.include_router(analysis_router, prefix="/api")
app.include_router(jobs_router, prefix="/api")
app.include_router(config_router, prefix="/api")
app.include_router(reports_router, prefix="/api")


def start():
    import uvicorn
    uvicorn.run("web.backend.main:app", host="127.0.0.1", port=8000, reload=True)


if __name__ == "__main__":
    start()
