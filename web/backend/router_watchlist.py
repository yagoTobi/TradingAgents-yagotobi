"""Watchlist router — cloud-guarded CRUD for stored watch intents (cockpit T28).

A watchlist entry records an instrument the user wants to track, a free-text
thesis, and an OPTIONAL price trigger (``trigger_price`` + ``trigger_direction``)
that is *stored intent only* — no evaluation/alerting fires here (that is D14,
surfaced later in Wave 7). Entries are NOT coupled to ``positions_snapshot``:
you can watch an instrument you have never held.

Mirrors the conventions already established in ``router_digest.py`` and
``router_portfolio.py``:
  - every route short-circuits to ``LocalOnlyUnavailable`` in cloud mode BEFORE
    touching the DB or the executor,
  - blocking DB work is offloaded to ``app.state.portfolio_executor`` and bounded
    by ``asyncio.wait_for``,
  - all user input is validated by Pydantic and bound as SQL parameters by the
    store (no string interpolation of input anywhere).
"""

from __future__ import annotations

import asyncio
import logging
import sqlite3
import time

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, field_validator

from tradingagents.dataflows.utils import safe_ticker_component
from tradingagents.storage import ledger_store
from tradingagents.storage.artifacts import is_cloud_mode

router = APIRouter()
logger = logging.getLogger(__name__)

WATCHLIST_FETCH_TIMEOUT_S = 10.0
MAX_THESIS_NOTE_LEN = ledger_store.MAX_THESIS_NOTE_LEN
_TRIGGER_DIRECTIONS = ledger_store.WATCHLIST_TRIGGER_DIRECTIONS


class LocalOnlyUnavailable(BaseModel):
    """Response body signalling the watchlist is disabled in cloud mode."""

    available: bool = False
    reason: str = "local-only"


def _cloud_unavailable() -> LocalOnlyUnavailable | None:
    if is_cloud_mode():
        return LocalOnlyUnavailable()
    return None


def _normalized_note(value: str) -> str:
    value = value.strip()
    if not value:
        raise ValueError("thesis_note must not be empty")
    if len(value) > MAX_THESIS_NOTE_LEN:
        raise ValueError(f"thesis_note exceeds {MAX_THESIS_NOTE_LEN} characters")
    return value


def _normalized_direction(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.strip().lower()
    if value not in _TRIGGER_DIRECTIONS:
        raise ValueError(f"trigger_direction must be one of {_TRIGGER_DIRECTIONS}")
    return value


class WatchlistEntry(BaseModel):
    """One watchlist row as returned by the API: instrument, subcategory, thesis note, and optional trigger."""

    watchlist_id: int
    instrument_key: str
    symbol: str
    isin: str | None = None
    subcategory_id: int
    thesis_note: str
    trigger_price: float | None = None
    trigger_direction: str | None = None
    created_at: float
    updated_at: float
    archived_at: float | None = None


class WatchlistListResponse(BaseModel):
    """Response envelope for a watchlist listing: the ``entries`` plus their ``total`` count."""

    entries: list[WatchlistEntry]
    total: int


class OkResponse(BaseModel):
    """Minimal success envelope: ``{"ok": true}``."""

    ok: bool = True


class _WatchlistCreate(BaseModel):
    symbol: str
    thesis_note: str
    isin: str | None = None
    subcategory_id: int | None = None
    trigger_price: float | None = None
    trigger_direction: str | None = None

    @field_validator("symbol")
    @classmethod
    def _v_symbol(cls, v: str) -> str:
        v = (v or "").strip().upper()
        if not v:
            raise ValueError("symbol must not be empty")
        try:
            safe_ticker_component(v, max_len=32)
        except ValueError as exc:
            raise ValueError(f"symbol contains disallowed characters: {exc}") from exc
        return v

    @field_validator("isin")
    @classmethod
    def _v_isin(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v = v.strip().upper()
        if not v:
            return None
        try:
            safe_ticker_component(v, max_len=32)
        except ValueError as exc:
            raise ValueError(f"isin contains disallowed characters: {exc}") from exc
        return v

    @field_validator("thesis_note")
    @classmethod
    def _v_note(cls, v: str) -> str:
        return _normalized_note(v)

    @field_validator("trigger_direction")
    @classmethod
    def _v_direction(cls, v: str | None) -> str | None:
        return _normalized_direction(v)


class _WatchlistUpdate(BaseModel):
    subcategory_id: int | None = None
    thesis_note: str | None = None
    trigger_price: float | None = None
    trigger_direction: str | None = None
    archived: bool | None = None

    @field_validator("thesis_note")
    @classmethod
    def _v_note(cls, v: str | None) -> str | None:
        if v is None:
            return None
        return _normalized_note(v)

    @field_validator("trigger_direction")
    @classmethod
    def _v_direction(cls, v: str | None) -> str | None:
        return _normalized_direction(v)


@router.get(
    "/portfolio/watchlist",
    response_model=WatchlistListResponse | LocalOnlyUnavailable,
)
async def list_watchlist(
    request: Request,
    subcategory_id: int | None = Query(None),
    include_archived: bool = Query(False),
) -> WatchlistListResponse | LocalOnlyUnavailable:
    """List watchlist entries (active-only unless ``include_archived``)."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable

    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor

    def _read() -> list[dict]:
        with ledger_store.open_db() as conn:
            return ledger_store.list_watchlist(
                conn, subcategory_id=subcategory_id, include_archived=include_archived
            )

    try:
        rows = await asyncio.wait_for(
            loop.run_in_executor(executor, _read),
            timeout=WATCHLIST_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("list_watchlist error: %s", e)
        rows = []
    return WatchlistListResponse(
        entries=[WatchlistEntry(**r) for r in rows], total=len(rows)
    )


@router.post(
    "/portfolio/watchlist",
    response_model=WatchlistEntry | LocalOnlyUnavailable,
)
async def create_watchlist(
    body: _WatchlistCreate, request: Request
) -> WatchlistEntry | LocalOnlyUnavailable:
    """Create a watchlist entry. 404 unknown bucket, 409 duplicate in that bucket."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable

    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    instrument_key = ledger_store.make_instrument_key(body.isin, body.symbol)

    def _write():
        with ledger_store.open_db() as conn:
            if body.subcategory_id is not None and ledger_store.get_subcategory(
                conn, body.subcategory_id
            ) is None:
                return ("nobucket", None)
            try:
                return ledger_store.create_watchlist_entry(
                    conn,
                    instrument_key=instrument_key,
                    symbol=body.symbol,
                    isin=body.isin,
                    subcategory_id=body.subcategory_id,
                    thesis_note=body.thesis_note,
                    trigger_price=body.trigger_price,
                    trigger_direction=body.trigger_direction,
                )
            except sqlite3.IntegrityError:
                return ("dup", None)

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(executor, _write),
            timeout=WATCHLIST_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("create_watchlist error: %s", e)
        raise HTTPException(status_code=500, detail="Create failed") from e

    if isinstance(result, tuple):
        if result[0] == "nobucket":
            raise HTTPException(
                status_code=404, detail=f"Subcategory id={body.subcategory_id} not found"
            )
        raise HTTPException(
            status_code=409,
            detail="This instrument is already on the watchlist in that bucket",
        )
    return WatchlistEntry(**result)


@router.patch(
    "/portfolio/watchlist/{watchlist_id}",
    response_model=WatchlistEntry | LocalOnlyUnavailable,
)
async def update_watchlist(
    watchlist_id: int, body: _WatchlistUpdate, request: Request
) -> WatchlistEntry | LocalOnlyUnavailable:
    """Patch a watchlist entry. 404 unknown entry/bucket, 409 duplicate on move."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable

    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor
    fields = body.model_dump(exclude_unset=True)

    def _write():
        with ledger_store.open_db() as conn:
            if ledger_store.get_watchlist_entry(conn, watchlist_id) is None:
                return ("notfound", None)
            kwargs: dict = {}
            if "thesis_note" in fields and body.thesis_note is not None:
                kwargs["thesis_note"] = body.thesis_note
            if "trigger_price" in fields:
                kwargs["trigger_price"] = body.trigger_price
            if "trigger_direction" in fields:
                kwargs["trigger_direction"] = body.trigger_direction
            if "archived" in fields:
                kwargs["archived_at"] = time.time() if body.archived else None
            if "subcategory_id" in fields:
                target = body.subcategory_id
                if target is None:
                    target = ledger_store.get_unassigned_id(conn)
                elif ledger_store.get_subcategory(conn, target) is None:
                    return ("nobucket", None)
                kwargs["subcategory_id"] = target
            try:
                return ledger_store.update_watchlist_entry(conn, watchlist_id, **kwargs)
            except sqlite3.IntegrityError:
                return ("dup", None)

    try:
        result = await asyncio.wait_for(
            loop.run_in_executor(executor, _write),
            timeout=WATCHLIST_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("update_watchlist error: %s", e)
        raise HTTPException(status_code=500, detail="Update failed") from e

    if isinstance(result, tuple):
        tag = result[0]
        if tag == "notfound":
            raise HTTPException(
                status_code=404, detail=f"Watchlist entry id={watchlist_id} not found"
            )
        if tag == "nobucket":
            raise HTTPException(
                status_code=404, detail=f"Subcategory id={body.subcategory_id} not found"
            )
        raise HTTPException(
            status_code=409,
            detail="This instrument is already on the watchlist in that bucket",
        )
    return WatchlistEntry(**result)


@router.delete(
    "/portfolio/watchlist/{watchlist_id}",
    response_model=OkResponse | LocalOnlyUnavailable,
)
async def delete_watchlist(
    watchlist_id: int, request: Request
) -> OkResponse | LocalOnlyUnavailable:
    """Hard-delete a watchlist entry. 404 if the id is unknown."""
    unavailable = _cloud_unavailable()
    if unavailable is not None:
        return unavailable

    loop = asyncio.get_event_loop()
    executor = request.app.state.portfolio_executor

    def _write() -> bool:
        with ledger_store.open_db() as conn:
            return ledger_store.delete_watchlist_entry(conn, watchlist_id)

    try:
        deleted = await asyncio.wait_for(
            loop.run_in_executor(executor, _write),
            timeout=WATCHLIST_FETCH_TIMEOUT_S,
        )
    except Exception as e:
        logger.warning("delete_watchlist error: %s", e)
        raise HTTPException(status_code=500, detail="Delete failed") from e

    if not deleted:
        raise HTTPException(
            status_code=404, detail=f"Watchlist entry id={watchlist_id} not found"
        )
    return OkResponse()
