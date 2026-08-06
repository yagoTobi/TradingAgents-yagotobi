"""Typed models for IBKR ledger ingestion.

These are wire-shape models — what the Flex parser emits and the ledger store
consumes. Use plain dataclasses (not Pydantic) for zero-dep, lossless round-trip
to/from sqlite rows. Validation lives in the parsers, not here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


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
    def from_ibkr(cls, raw: Optional[str]) -> "AssetClass":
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
    def from_signed_qty(cls, qty: float) -> "BuySell":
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
    ib_order_id: Optional[str] = None
    isin: Optional[str] = None
    listing_exchange: Optional[str] = None
    executing_exchange: Optional[str] = None
    taxes: float = 0.0
    other_fees: float = 0.0
    settle_dt: Optional[str] = None
    order_dt: Optional[str] = None
    open_close: Optional[OpenClose] = None
    lot_id: Optional[str] = None
    notes: Optional[str] = None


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
    isin: Optional[str] = None
    pay_date: Optional[str] = None
    ratio: Optional[float] = None
    cash_per_share: Optional[float] = None
    currency: Optional[str] = None
    quantity_delta: Optional[float] = None
    cash_delta: Optional[float] = None
    fx_rate_to_base: Optional[float] = None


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
    description: Optional[str] = None
    fx_rate_to_base: Optional[float] = None


@dataclass
class Position:
    """Broker-reported position from Activity Flex Open Positions section.

    Used for reconciliation against ledger-derived positions. Not persisted
    directly — feeds into ``reconcile.py``.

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
    cost_price: Optional[float] = None
    cost_basis: Optional[float] = None
    close_price: Optional[float] = None
    market_value: Optional[float] = None
    unrealized_pnl: Optional[float] = None
    report_date: Optional[str] = None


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
    level_of_detail: Optional[str] = None


@dataclass
class InstrumentInfo:
    """Symbol -> Conid + ISIN + listing-exchange map.

    Activity Statement CSVs lack Conid in the Trades section, but the
    Financial Instrument Information section provides the join. Used during
    CSV bootstrap to enrich trade rows.
    """
    symbol: str
    asset_class: AssetClass
    description: Optional[str] = None
    con_id: Optional[int] = None
    isin: Optional[str] = None
    listing_exchange: Optional[str] = None
    multiplier: Optional[float] = None


@dataclass
class FlexPullResult:
    """What a single Flex Web Service round-trip produces.

    Returned by ``flex_client.fetch`` and consumed by ``ledger_store`` writers.
    """
    run_id: str
    query_id: int
    pulled_at: float
    period_from: Optional[str]
    period_to: Optional[str]
    xml_path: str
    xml_sha256: str
    trades: list[TradeRow] = field(default_factory=list)
    corporate_actions: list[CorporateAction] = field(default_factory=list)
    cash_flows: list[CashFlow] = field(default_factory=list)
    positions: list[Position] = field(default_factory=list)
    fx_rates: list[FxRate] = field(default_factory=list)
    instruments: list[InstrumentInfo] = field(default_factory=list)
    cash_reports: list[CashReportEntry] = field(default_factory=list)
    status: str = "ok"
    error_message: Optional[str] = None
