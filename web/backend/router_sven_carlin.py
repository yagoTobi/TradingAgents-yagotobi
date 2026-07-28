"""Sven Carlin Research Platform router — backed by a committed data snapshot.

Serves ``news/sven_carlin/`` (see that directory's ``README.md`` for
provenance): a copied, committed snapshot of the standalone Sven Carlin
Research Platform's ``data-extracted/`` output. Mirrors the "committed
config, not resolved live" pattern already used for
``news/youtube_channels.yaml`` — no runtime dependency on a path outside this
repo, so it works the same in local dev, CI, and any cloud deploy.

Purely read-only: every endpoint reads static JSON/MDX off disk. No database,
no ``is_cloud_mode()`` gating (unlike ``router_digest.py``, which depends on a
local SQLite DB) — this data ships with the repo.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any

import yaml
from fastapi import APIRouter, HTTPException

router = APIRouter()

_FRONTMATTER = re.compile(r"\A---\n(.*?)\n---\n?(.*)\Z", re.DOTALL)


def _data_dir() -> Path:
    """Path to the committed Sven Carlin data snapshot.

    Overridable via ``TRADINGAGENTS_SVEN_CARLIN_DATA_PATH`` for tests /
    alternate deployments, mirroring ``youtube.py``'s ``_channels_yaml_path``.
    """
    override = os.environ.get("TRADINGAGENTS_SVEN_CARLIN_DATA_PATH")
    if override:
        return Path(override).expanduser()
    return Path(__file__).resolve().parents[2] / "news" / "sven_carlin"


def _load_json(relpath: str) -> Any:
    path = _data_dir() / relpath
    if not path.exists():
        raise HTTPException(status_code=404, detail=f"{relpath} not found")
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"{relpath} unreadable: {exc}") from exc


def _parse_mdx(text: str) -> dict[str, Any]:
    """Split an MDX file into YAML frontmatter + markdown body.

    Returns ``{"frontmatter": {...}, "body": "..."}``. A file with no
    ``---``-delimited frontmatter is returned as ``{"frontmatter": {}, "body": text}``.
    """
    match = _FRONTMATTER.match(text)
    if not match:
        return {"frontmatter": {}, "body": text}
    raw_frontmatter, body = match.groups()
    try:
        frontmatter = yaml.safe_load(raw_frontmatter) or {}
    except yaml.YAMLError:
        frontmatter = {}
    return {"frontmatter": frontmatter, "body": body.strip()}


def _stock_tickers() -> list[str]:
    stocks_dir = _data_dir() / "stocks"
    if not stocks_dir.exists():
        return []
    return sorted({p.stem for p in stocks_dir.glob("*.json")})


def _load_stock(ticker: str) -> dict[str, Any]:
    ticker = ticker.upper()
    profile = _load_json(f"stocks/{ticker}.json")
    mdx_path = _data_dir() / "stocks" / f"{ticker}.mdx"
    writeup = _parse_mdx(mdx_path.read_text(encoding="utf-8")) if mdx_path.exists() else None
    return {**profile, "writeup": writeup}


@router.get("/sven-carlin/coverage")
async def get_sven_carlin_coverage() -> dict:
    """The watchlist/coverage table: price vs. intrinsic value per ticker."""
    return {"items": _load_json("meta/coverage.json")}


@router.get("/sven-carlin/philosophy")
async def get_sven_carlin_philosophy() -> dict:
    """Sven's investing framework: philosophy prose, risk/reward quadrant, FTSE-AIM notes."""
    return {
        "philosophy": _load_json("meta/philosophy.json"),
        "quadrant": _load_json("meta/quadrant.json"),
        "ftse_aim": _load_json("meta/ftse-aim.json"),
    }


@router.get("/sven-carlin/stocks")
async def list_sven_carlin_stocks() -> dict:
    """Lightweight list for a browsable stock index (no MDX write-up body)."""
    items = [_load_json(f"stocks/{ticker}.json") for ticker in _stock_tickers()]
    return {"items": items, "total": len(items)}


@router.get("/sven-carlin/stocks/{ticker}")
async def get_sven_carlin_stock(ticker: str) -> dict:
    """Full per-stock profile: JSON fields + parsed MDX write-up when available."""
    if ticker.upper() not in _stock_tickers():
        raise HTTPException(status_code=404, detail=f"Unknown ticker: {ticker}")
    return _load_stock(ticker)


@router.get("/sven-carlin/portfolios")
async def list_sven_carlin_portfolios() -> dict:
    """Model / diversified / personal / old-educational portfolios."""
    portfolios_dir = _data_dir() / "portfolios"
    if not portfolios_dir.exists():
        return {"items": []}
    items = [
        _load_json(f"portfolios/{p.name}")
        for p in sorted(portfolios_dir.glob("*.json"))
    ]
    return {"items": items, "total": len(items)}


@router.get("/sven-carlin/timeline")
async def get_sven_carlin_timeline(ticker: str | None = None, limit: int = 200) -> dict:
    """Dated event log (emails, analyses), optionally filtered to one ticker."""
    events = _load_json("timeline/events.json")
    if not isinstance(events, list):
        events = []
    if ticker:
        events = [e for e in events if e.get("ticker") == ticker.upper()]
    return {"items": events[:limit], "total": len(events)}


@router.get("/sven-carlin/valuations")
async def get_sven_carlin_valuations() -> dict:
    """Extracted valuation spreadsheet data."""
    return {"data": _load_json("valuations/excel.json")}
