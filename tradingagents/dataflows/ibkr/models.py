"""Typed models for IBKR ledger ingestion.

These are wire-shape models — what the Flex parser emits and the ledger store
consumes. Use plain dataclasses (not Pydantic) for zero-dep, lossless round-trip
to/from sqlite rows. Validation lives in the parsers, not here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class AssetClass(str, Enum):
    STK = "STK"
    ETF = "ETF"
    OPT = "OPT"
    FUT = "FUT"
    CASH = "CASH"
    BOND = "BOND"
    FUND = "FUND"
    OTHER = "OTHER"

    @classmethod
    def from_ibkr(cls, raw: str | None) -> AssetClass:
        if not raw:
            return cls.OTHER
        m = {
            "STK": cls.STK,
            "Stocks": cls.STK,
            "Stock": cls.STK,
            "ETF": cls.ETF,
            "OPT": cls.OPT,
            "Options": cls.OPT,
            "FUT": cls.FUT,
            "Futures": cls.FUT,
            "CASH": cls.CASH,
            "Forex": cls.CASH,
            "BOND": cls.BOND,
            "Bonds": cls.BOND,
            "FUND": cls.FUND,
            "Mutual Funds": cls.FUND,
        }
        return m.get(raw, cls.OTHER)


class BuySell(str, Enum):
    BUY = "BUY"
    SELL = "SELL"

    @classmethod
    def from_signed_qty(cls, qty: float) -> BuySell:
        return cls.BUY if qty >= 0 else cls.SELL


class OpenClose(str, Enum):
    OPEN = "O"
    CLOSE = "C"


class CorporateActionType(str, Enum):
    SPLIT = "SPLIT"
    SPINOFF = "SPINOFF"
    DIV_CASH = "DIV_CASH"
    DIV_STOCK = "DIV_STOCK"
    MERGER = "MERGER"
    RIGHTS = "RIGHTS"
    NAME_CHANGE = "NAME_CHANGE"
    OTHER = "OTHER"


class CashFlowType(str, Enum):
    DEPOSIT = "DEPOSIT"
    WITHDRAWAL = "WITHDRAWAL"
    INTEREST_RECEIVED = "INTEREST_RECEIVED"
    INTEREST_PAID = "INTEREST_PAID"
    FEE = "FEE"
    DIVIDEND = "DIVIDEND"
    WITHHOLDING_TAX = "WITHHOLDING_TAX"
    TRANSFER = "TRANSFER"
    OTHER = "OTHER"


@dataclass
class TradeRow:
    """One execution. Append-only into ``ledger_trades``."""
    account_id: str
    ib_exec_id: str  # idempotency key
    con_id: int
    symbol: str
    asset_class: AssetClass
    currency: str
    base_currency: str
    quantity_signed: float
    trade_price: float
    proceeds: float
    ib_commission: float
    fx_rate_to_base: float
    trade_dt: str  # ISO 8601
    buy_sell: BuySell
    source: str
    source_run_id: str
    ingested_at: float
    # Optional / nullable
    ib_order_id: str | None = None
    isin: str | None = None
    listing_exchange: str | None = None
    executing_exchange: str | None = None
    taxes: float = 0.0
    other_fees: float = 0.0
    settle_dt: str | None = None
    order_dt: str | None = None
    open_close: OpenClose | None = None
    lot_id: str | None = None
    notes: str | None = None


@dataclass
class CorporateAction:
    """Append-only into ``ledger_corporate_actions``."""
    account_id: str
    con_id: int
    symbol: str
    action_type: CorporateActionType
    ex_date: str  # YYYY-MM-DD
    description: str
    source: str
    source_run_id: str
    ingested_at: float
    isin: str | None = None
    pay_date: str | None = None
    ratio: float | None = None
    cash_per_share: float | None = None
    currency: str | None = None
    quantity_delta: float | None = None
    cash_delta: float | None = None
    fx_rate_to_base: float | None = None


@dataclass
class CashFlow:
    """Append-only into ``ledger_cash_flows``."""
    account_id: str
    flow_id: str  # idempotency key
    currency: str
    amount: float
    flow_type: CashFlowType
    flow_dt: str
    source: str
    source_run_id: str
    ingested_at: float
    description: str | None = None
    fx_rate_to_base: float | None = None


@dataclass
class Position:
    """Broker-reported position from Activity Flex Open Positions section.

    Used for reconciliation against ledger-derived positions and persisted as
    the broker's authoritative point-in-time market-value/P&L snapshot.

    ``report_date`` is the IBKR-reported as-of date for the row. When the
    Activity Flex query has ``Breakout by Day = Yes``, one OpenPosition row
    is emitted *per business day in the period*, so the reconciler must
    filter to the requested as-of date to avoid double-counting.
    """
    account_id: str
    con_id: int
    symbol: str
    asset_class: AssetClass
    currency: str
    quantity: float
    cost_price: float | None = None
    cost_basis: float | None = None
    close_price: float | None = None
    market_value: float | None = None
    unrealized_pnl: float | None = None
    fx_rate_to_base: float | None = None
    level_of_detail: str | None = None
    report_date: str | None = None


@dataclass
class FxRate:
    """One daily FX rate. Truncate-and-rebuild into ``fx_rates_daily``."""
    date: str  # YYYY-MM-DD
    currency: str
    base_currency: str
    rate: float


@dataclass
class CashReportEntry:
    """One ``<CashReportCurrency>`` row from the Activity Flex ``<CashReport>``.

    This is IBKR's OWN authoritative point-in-time cash balance — no
    reconstruction, no double-count risk, no missing-history risk. ``ending_cash``
    is the balance IBKR reports for the row.

    ``currency`` is either a native ISO code (``level_of_detail == "Currency"``)
    or the sentinel ``"BASE_SUMMARY"`` (``level_of_detail == "BaseCurrency"``),
    whose ``ending_cash`` is the account total expressed in the reporting base
    currency. Upserted into ``cash_report_snapshot`` keyed on
    ``(as_of_date, account_id, currency)`` so a re-pull for the same date
    overwrites rather than duplicates.
    """
    account_id: str
    currency: str
    ending_cash: float
    as_of_date: str  # normalized from the row's toDate, YYYY-MM-DD
    source: str
    source_run_id: str
    ingested_at: float
    level_of_detail: str | None = None


@dataclass
class EquitySummary:
    """IBKR base-currency account equity for one report date.

    ``total`` is IBKR's authoritative NAV. The component fields are retained
    so consumers can explain the total, including dividend and interest
    accruals that are not part of cash or open-position market value.
    """
    account_id: str
    currency: str
    report_date: str
    cash: float
    stock: float
    funds: float
    dividend_accruals: float
    interest_accruals: float
    total: float
    source_run_id: str
    ingested_at: float
    bonds: float = 0.0
    options: float = 0.0
    other: float = 0.0


@dataclass
class NavChange:
    """IBKR's official period-level account performance decomposition.

    Values are expressed in ``currency`` except ``twr``, which IBKR reports in
    percentage points (``7.89`` means 7.89%, not 0.0789). ``raw_fields`` keeps
    every source attribute so adding a new dashboard component never requires
    reparsing private XML from scratch.
    """

    account_id: str
    currency: str
    period_from: str
    period_to: str
    starting_value: float
    ending_value: float
    twr: float | None
    deposits_withdrawals: float
    mtm: float
    realized: float
    change_in_unrealized: float
    dividends: float
    interest: float
    withholding_tax: float
    commissions: float
    transaction_tax: float
    other_fees: float
    fx_translation: float
    change_in_dividend_accruals: float
    change_in_interest_accruals: float
    other: float
    source_run_id: str
    ingested_at: float
    raw_fields: dict[str, Any] = field(default_factory=dict)


@dataclass
class InstrumentInfo:
    """Symbol -> Conid + ISIN + listing-exchange map.

    Activity Statement CSVs lack Conid in the Trades section, but the
    Financial Instrument Information section provides the join. Used during
    CSV bootstrap to enrich trade rows.
    """
    symbol: str
    asset_class: AssetClass
    description: str | None = None
    con_id: int | None = None
    isin: str | None = None
    listing_exchange: str | None = None
    multiplier: float | None = None


@dataclass
class FlexPullResult:
    """What a single Flex Web Service round-trip produces.

    Returned by ``flex_client.fetch`` and consumed by ``ledger_store`` writers.
    """
    run_id: str
    query_id: int
    pulled_at: float
    period_from: str | None
    period_to: str | None
    xml_path: str
    xml_sha256: str
    trades: list[TradeRow] = field(default_factory=list)
    corporate_actions: list[CorporateAction] = field(default_factory=list)
    cash_flows: list[CashFlow] = field(default_factory=list)
    positions: list[Position] = field(default_factory=list)
    fx_rates: list[FxRate] = field(default_factory=list)
    instruments: list[InstrumentInfo] = field(default_factory=list)
    cash_reports: list[CashReportEntry] = field(default_factory=list)
    equity_summaries: list[EquitySummary] = field(default_factory=list)
    nav_changes: list[NavChange] = field(default_factory=list)
    status: str = "ok"
    error_message: str | None = None
