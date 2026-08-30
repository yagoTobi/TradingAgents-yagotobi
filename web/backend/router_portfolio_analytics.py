from __future__ import annotations

import asyncio
from functools import partial

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from tradingagents.storage import ledger_store

from .portfolio_analytics import build_analytics_payload
from .portfolio_backcast import build_backcast_payload

router = APIRouter()


class MandateDraftRequest(BaseModel):
    version_label: str
    effective_from: str
    objective: str
    base_currency: str = "EUR"
    benchmark: str
    time_horizon: str
    liquidity_needs: str
    drawdown_tolerance: str
    exclusions: list[str] = Field(default_factory=list)
    notes: str = ""
    rules: list[dict] = Field(default_factory=list)


@router.get("/portfolio/analytics")
async def get_portfolio_analytics(
    request: Request,
    account_id: str | None = None,
    from_date: str | None = Query(None, alias="from"),
    to_date: str | None = Query(None, alias="to"),
):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        request.app.state.portfolio_executor,
        partial(
            build_analytics_payload,
            account_id,
            from_date=from_date,
            to_date=to_date,
        ),
    )


@router.get("/portfolio/analytics/mandates")
async def get_mandates():
    with ledger_store.open_db() as conn:
        return {"mandates": ledger_store.list_mandates(conn)}


@router.get("/portfolio/analytics/backcast")
async def get_portfolio_backcast(
    request: Request,
    account_id: str = "U12126276",
    years: int = Query(3, ge=1, le=5),
):
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(
        request.app.state.portfolio_executor,
        partial(build_backcast_payload, account_id, years=years),
    )


@router.post("/portfolio/analytics/mandates", status_code=201)
async def create_mandate_draft(body: MandateDraftRequest):
    with ledger_store.open_db() as conn:
        return ledger_store.create_mandate_draft(
            conn,
            mandate=body.model_dump(exclude={"rules"}),
            rules=body.rules,
        )


@router.post("/portfolio/analytics/mandates/{mandate_id}/activate")
async def activate_mandate(mandate_id: str):
    try:
        with ledger_store.open_db() as conn:
            return ledger_store.activate_mandate(conn, mandate_id=mandate_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Mandate not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
