"""Canonical API contracts for the portfolio backend and frontend.

These Pydantic models are the single source of truth for portfolio JSON. The
frontend TypeScript definitions are generated from this module by
``scripts/generate_portfolio_ts.py``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class PortfolioContractModel(BaseModel):
    """Base model for stable JSON response contracts."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)


class PortfolioLot(PortfolioContractModel):
    trade_dt: str
    quantity: float
    price_native: float
    currency: str | None = None


class PortfolioSubcategory(PortfolioContractModel):
    id: int
    label: str
    color_hex: str


class PortfolioPosition(PortfolioContractModel):
    symbol: str
    asset_class: str
    currency: str | None = None
    listing_exchange: str | None = None
    quantity: float
    avg_cost_base: float
    value: float
    value_basis: Literal["market", "cost"]
    weight_pct: float
    realized_pnl_ytd_base: float
    analyst_ticker: str
    ticker_unverified: bool
    name: str
    sector: str
    unrealized_pnl_base: float | None = None
    first_bought: str | None = None
    lots: list[PortfolioLot] = Field(default_factory=list)
    isin: str | None = None
    instrument_key: str
    subcategory: PortfolioSubcategory


class AssetClassAllocation(PortfolioContractModel):
    asset_class: str
    value: float
    weight_pct: float


class SectorAllocation(PortfolioContractModel):
    sector: str
    value: float
    weight_pct: float


class SubcategoryAllocation(PortfolioSubcategory):
    value: float
    weight_pct: float


class CashCurrencyAmount(PortfolioContractModel):
    currency: str
    amount: float


class PortfolioCash(PortfolioContractModel):
    by_currency: list[CashCurrencyAmount] = Field(default_factory=list)
    base_currency: str | None = None
    total_base: float
    basis: Literal["confident", "degraded"]
    degraded_currencies: list[str] = Field(default_factory=list)


class SinceExit(PortfolioContractModel):
    analyst_ticker: str | None = None
    ticker_unverified: bool | None = None
    as_of: str | None = None
    exit_price: float | None = None
    current_price: float | None = None
    pct_change: float | None = None


class ClosedPosition(PortfolioContractModel):
    account_id: str
    con_id: int
    symbol: str
    name: str | None = None
    isin: str | None = None
    listing_exchange: str | None = None
    asset_class: str
    currency: str
    base_currency: str | None = None
    matching_rule: Literal["FIFO"] = "FIFO"
    view: Literal["management"] = "management"
    episode_index: int
    quantity: float
    entry_date: str
    entry_avg_price_native: float
    entry_avg_price_base: float
    exit_date: str
    exit_avg_price_native: float
    exit_avg_price_base: float
    cost_basis_base: float
    proceeds_base: float
    fees_base: float
    realized_pnl_base: float
    holding_period_days: int
    since_exit: SinceExit | None = None
    subcategory: PortfolioSubcategory | None = None


class ClosedPositionsResponse(PortfolioContractModel):
    matching_rule: Literal["FIFO"] = "FIFO"
    view: Literal["management"] = "management"
    closed_positions: list[ClosedPosition] = Field(default_factory=list)
    unmatched_count: int = 0
    available: bool = True
    reason: str | None = None


class PortfolioResponse(PortfolioContractModel):
    reconciled: bool = False
    account_id: str | None = None
    as_of_date: str | None = None
    holdings_basis: Literal["broker", "ledger"] = "ledger"
    nav_eur: float = 0
    nav_basis: Literal["market", "cost", "mixed"] = "cost"
    nav_degraded: bool = False
    cash: PortfolioCash | None = None
    positions: list[PortfolioPosition] = Field(default_factory=list)
    allocation_by_asset_class: list[AssetClassAllocation] = Field(default_factory=list)
    allocation_by_sector: list[SectorAllocation] = Field(default_factory=list)
    allocation_by_subcategory: list[SubcategoryAllocation] = Field(default_factory=list)
    closed_history: ClosedPositionsResponse = Field(default_factory=ClosedPositionsResponse)


class PriceReturnWindow(PortfolioContractModel):
    pct: float
    start_date: str
    start_close: float


class PriceReturnWindows(PortfolioContractModel):
    five_days: PriceReturnWindow | None = Field(default=None, alias="5d")
    two_weeks: PriceReturnWindow | None = Field(default=None, alias="2w")
    one_month: PriceReturnWindow | None = Field(default=None, alias="1m")
    three_months: PriceReturnWindow | None = Field(default=None, alias="3m")
    six_months: PriceReturnWindow | None = Field(default=None, alias="6m")
    year_to_date: PriceReturnWindow | None = Field(default=None, alias="ytd")
    one_year: PriceReturnWindow | None = Field(default=None, alias="1y")
    three_years: PriceReturnWindow | None = Field(default=None, alias="3y")
    five_years: PriceReturnWindow | None = Field(default=None, alias="5y")


class PriceReturns(PortfolioContractModel):
    ticker: str | None = None
    as_of: str | None = None
    latest_close: float | None = None
    windows: PriceReturnWindows = Field(default_factory=PriceReturnWindows)


class PortfolioReturnInstrumentRequest(PortfolioContractModel):
    key: str
    ticker: str
    isin: str | None = None


class PortfolioReturnsBatchRequest(PortfolioContractModel):
    instruments: list[PortfolioReturnInstrumentRequest]


class PortfolioReturnItem(PriceReturns):
    key: str


class PortfolioReturnsBatchResponse(PortfolioContractModel):
    items: list[PortfolioReturnItem] = Field(default_factory=list)


class PortfolioSubcategoryBucket(PortfolioSubcategory):
    sort_order: int
    is_seed: int
    deletable: int


class PortfolioSubcategoriesResponse(PortfolioContractModel):
    subcategories: list[PortfolioSubcategoryBucket] = Field(default_factory=list)
