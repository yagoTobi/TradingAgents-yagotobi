"""Bootstrap parser for IBKR Activity Statement CSVs.

Activity Statements (the user-friendly multi-section CSV exports from IBKR's
Reports UI) are lossy compared to Flex XML — no ``IBExecID``, no ``ConID`` in
the Trades section, no ``FXRateToBase`` per trade. We only use this format to
seed history that predates the Flex Web Service token.

The parser:
1. Walks the multi-section CSV (each section has its own header row).
2. Builds a symbol -> ConID + ISIN + ListingExchange map from the
   ``Financial Instrument Information`` section.
3. Emits ``TradeRow``, ``CashFlow``, ``CorporateAction``, ``Position`` and
   ``InstrumentInfo`` models with ``source = activity_statement_csv`` so a
   future TCF Flex pull covering the same period can supersede them.

Idempotency: trade rows get a synthetic ``ib_exec_id`` derived from
``(account, symbol, datetime, qty, price)``. If the same CSV is re-parsed
the synthetic id is stable, so re-runs are no-ops.
"""

from __future__ import annotations

import csv
import hashlib
import logging
import time
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    CashFlow,
    CashFlowType,
    CorporateAction,
    CorporateActionType,
    FlexPullResult,
    InstrumentInfo,
    OpenClose,
    Position,
    TradeRow,
)


logger = logging.getLogger(__name__)


# ---------- low-level CSV walker ----------


@dataclass
class _SectionRow:
    section: str
    discriminator: str  # "Header" | "Data" | "SubTotal" | "Total" | ...
    cells: list[str]


def _iter_section_rows(path: Path) -> Iterator[_SectionRow]:
    with path.open("r", newline="", encoding="utf-8") as f:
        reader = csv.reader(f)
        for row in reader:
            if not row:
                continue
            section = row[0]
            discriminator = row[1] if len(row) > 1 else ""
            cells = row[2:]
            yield _SectionRow(section=section, discriminator=discriminator, cells=cells)


def _group_by_section(path: Path) -> dict[str, dict]:
    """Returns {section_name: {"headers": [...], "rows": [list[str], ...]}}.

    Some sections appear more than once with different headers (e.g., ``Trades``
    has both base-currency and native-currency variants). We keep the *first*
    headers seen for each section and merge data rows in order.
    """
    out: dict[str, dict] = {}
    current_headers: dict[str, list[str]] = {}
    for srow in _iter_section_rows(path):
        if srow.discriminator == "Header":
            if srow.section not in current_headers:
                current_headers[srow.section] = srow.cells
                out.setdefault(srow.section, {"headers": srow.cells, "rows": []})
            else:
                # Subsequent header for same section — record its column shape
                # so the next data rows aligned to it can be skipped (we only
                # honour the primary header to keep schema deterministic).
                current_headers[srow.section] = srow.cells
        elif srow.discriminator == "Data":
            current = current_headers.get(srow.section)
            primary = out.get(srow.section, {}).get("headers")
            if current is None or primary is None:
                continue
            if current != primary:
                # data row belongs to a secondary header shape; skip
                continue
            out[srow.section]["rows"].append(srow.cells)
        # ignore SubTotal / Total / others
    return out


def _row_to_dict(headers: list[str], cells: list[str]) -> dict[str, str]:
    return {h: (cells[i] if i < len(cells) else "") for i, h in enumerate(headers)}


def _strip_num(s: str) -> Optional[float]:
    if s is None:
        return None
    s = s.strip().replace(",", "")
    if s == "" or s == "--":
        return None
    try:
        return float(s)
    except ValueError:
        return None


def _strip_int(s: str) -> Optional[int]:
    f = _strip_num(s)
    if f is None:
        return None
    return int(f)


def _parse_csv_dt(raw: str) -> Optional[str]:
    """Activity Statement uses ``yyyy-MM-dd, HH:mm:ss``. Normalize to ISO 8601."""
    if not raw:
        return None
    raw = raw.strip().strip('"')
    if not raw:
        return None
    # Accept ``2025-10-17, 03:00:57`` or ``2025-10-17`` etc.
    for fmt in ("%Y-%m-%d, %H:%M:%S", "%Y-%m-%d %H:%M:%S", "%Y-%m-%d"):
        try:
            dt = datetime.strptime(raw, fmt)
            return dt.strftime("%Y-%m-%d %H:%M:%S") if "%H" in fmt else dt.strftime("%Y-%m-%d")
        except ValueError:
            continue
    return raw  # last resort, preserve raw


# ---------- account / instrument helpers ----------


def _extract_account(grouped: dict[str, dict]) -> tuple[str, str]:
    """Returns (account_id, base_currency)."""
    info = grouped.get("Account Information")
    base_currency = "EUR"
    account_id = ""
    if info is None:
        return account_id, base_currency
    rows = info["rows"]
    headers = info["headers"]
    for cells in rows:
        d = _row_to_dict(headers, cells)
        name = d.get("Field Name", "")
        value = d.get("Field Value", "")
        if name == "Account":
            account_id = value
        elif name == "Base Currency":
            base_currency = value or base_currency
    return account_id, base_currency


def _extract_instruments(grouped: dict[str, dict]) -> tuple[list[InstrumentInfo], dict[str, InstrumentInfo]]:
    """Build a list of InstrumentInfo plus a symbol->info map for joins.

    The Symbol column may carry comma-separated aliases (e.g. ``"B41J, BRIJ"``)
    representing the primary listing plus alternate venue tickers. Map each
    alias to the same record so trade-row joins succeed regardless of which
    alias appears in the Trades section.
    """
    section = grouped.get("Financial Instrument Information")
    if section is None:
        return [], {}
    headers = section["headers"]
    rows = section["rows"]
    infos: list[InstrumentInfo] = []
    by_symbol: dict[str, InstrumentInfo] = {}
    for cells in rows:
        d = _row_to_dict(headers, cells)
        symbols_raw = d.get("Symbol", "").strip().strip('"')
        if not symbols_raw:
            continue
        aliases = [s.strip() for s in symbols_raw.split(",") if s.strip()]
        info = InstrumentInfo(
            symbol=aliases[0] if aliases else symbols_raw,
            asset_class=AssetClass.from_ibkr(d.get("Asset Category")),
            description=d.get("Description") or None,
            con_id=_strip_int(d.get("Conid", "")),
            isin=d.get("Security ID") or None,
            listing_exchange=d.get("Listing Exch") or None,
            multiplier=_strip_num(d.get("Multiplier", "")),
        )
        infos.append(info)
        for alias in aliases:
            by_symbol[alias] = info
    return infos, by_symbol


# ---------- section-specific parsers ----------


def _parse_trades(
    grouped: dict[str, dict],
    *,
    account_id: str,
    base_currency: str,
    instrument_map: dict[str, InstrumentInfo],
    source: str,
    source_run_id: str,
    ingested_at: float,
) -> list[TradeRow]:
    section = grouped.get("Trades")
    if section is None:
        return []
    headers = section["headers"]
    rows = section["rows"]
    # Discriminator column lives in row[0] of cells (DataDiscriminator value)
    # Headers should look like:
    # DataDiscriminator, Asset Category, Currency, Symbol, Date/Time,
    # Quantity, T. Price, C. Price, Proceeds, Comm/Fee, Basis,
    # Realized P/L, MTM P/L, Code
    out: list[TradeRow] = []
    for cells in rows:
        d = _row_to_dict(headers, cells)
        if d.get("DataDiscriminator", "").strip() != "Order":
            continue
        symbol = d.get("Symbol", "").strip()
        if not symbol:
            continue
        info = instrument_map.get(symbol)
        if info is None or info.con_id is None:
            logger.debug("Skipping CSV trade for unknown symbol/conid: %s", symbol)
            continue

        qty = _strip_num(d.get("Quantity"))
        price = _strip_num(d.get("T. Price"))
        if qty is None or price is None:
            continue
        proceeds = _strip_num(d.get("Proceeds")) or 0.0
        comm = _strip_num(d.get("Comm/Fee")) or 0.0
        trade_dt = _parse_csv_dt(d.get("Date/Time", "")) or ""
        code = d.get("Code", "")
        open_close: Optional[OpenClose] = None
        if "O" in code.split(";"):
            open_close = OpenClose.OPEN
        elif "C" in code.split(";"):
            open_close = OpenClose.CLOSE
        buy_sell = BuySell.from_signed_qty(qty)

        # Synthetic, deterministic exec id (CSV has none).
        sig = "|".join([account_id, symbol, trade_dt, f"{qty:.8f}", f"{price:.8f}"])
        ib_exec_id = "csv-" + hashlib.sha1(sig.encode()).hexdigest()[:16]

        out.append(
            TradeRow(
                account_id=account_id,
                ib_exec_id=ib_exec_id,
                con_id=info.con_id,
                symbol=info.symbol,  # canonical symbol from instrument map
                isin=info.isin,
                asset_class=info.asset_class,
                listing_exchange=info.listing_exchange,
                executing_exchange=None,
                currency=d.get("Currency") or base_currency,
                base_currency=base_currency,
                quantity_signed=qty,
                trade_price=price,
                proceeds=proceeds,
                ib_commission=comm,
                taxes=0.0,
                other_fees=0.0,
                fx_rate_to_base=1.0,  # unknown; cost-basis inputs in native ccy
                trade_dt=trade_dt,
                settle_dt=None,
                order_dt=None,
                open_close=open_close,
                lot_id=None,
                buy_sell=buy_sell,
                notes=code or None,
                source=source,
                source_run_id=source_run_id,
                ingested_at=ingested_at,
            )
        )
    return out


def _parse_open_positions(
    grouped: dict[str, dict],
    *,
    account_id: str,
    instrument_map: dict[str, InstrumentInfo],
) -> list[Position]:
    section = grouped.get("Open Positions")
    if section is None:
        return []
    headers = section["headers"]
    rows = section["rows"]
    out: list[Position] = []
    for cells in rows:
        d = _row_to_dict(headers, cells)
        # DataDiscriminator distinguishes "Summary" vs per-lot rows; we want Summary
        if d.get("DataDiscriminator", "").strip() not in ("Summary", "Data"):
            continue
        symbol = d.get("Symbol", "").strip()
        if not symbol:
            continue
        info = instrument_map.get(symbol)
        if info is None or info.con_id is None:
            continue
        qty = _strip_num(d.get("Quantity"))
        if qty is None:
            continue
        out.append(
            Position(
                account_id=account_id,
                con_id=info.con_id,
                symbol=info.symbol,
                asset_class=info.asset_class,
                currency=d.get("Currency") or "",
                quantity=qty,
                cost_price=_strip_num(d.get("Cost Price")),
                cost_basis=_strip_num(d.get("Cost Basis")),
                close_price=_strip_num(d.get("Close Price")),
                market_value=_strip_num(d.get("Value")),
                unrealized_pnl=_strip_num(d.get("Unrealized P/L")),
            )
        )
    return out


def _parse_cash_flows(
    grouped: dict[str, dict],
    *,
    account_id: str,
    source: str,
    source_run_id: str,
    ingested_at: float,
) -> list[CashFlow]:
    """Parse Deposits & Withdrawals, Dividends, Withholding Tax, Interest sections.

    Each is a flat per-currency-per-date table. Use deterministic synthetic ids.
    """
    from tradingagents.storage.ledger_store import make_cash_flow_id

    out: list[CashFlow] = []

    def _emit(section_name: str, flow_type: CashFlowType, date_col: str = "Date") -> None:
        section = grouped.get(section_name)
        if section is None:
            return
        headers = section["headers"]
        rows = section["rows"]
        for cells in rows:
            d = _row_to_dict(headers, cells)
            currency = d.get("Currency", "").strip()
            if not currency or currency.startswith("Total"):
                continue
            amount = _strip_num(d.get("Amount"))
            if amount is None:
                continue
            description = d.get("Description") or None
            flow_dt = _parse_csv_dt(d.get(date_col) or d.get("Settle Date") or "") or ""
            out.append(
                CashFlow(
                    account_id=account_id,
                    flow_id=make_cash_flow_id(account_id, currency, flow_dt, amount, flow_type),
                    currency=currency,
                    amount=amount,
                    flow_type=flow_type,
                    flow_dt=flow_dt,
                    description=description,
                    fx_rate_to_base=None,
                    source=source,
                    source_run_id=source_run_id,
                    ingested_at=ingested_at,
                )
            )

    _emit("Deposits & Withdrawals", CashFlowType.DEPOSIT, date_col="Settle Date")
    _emit("Dividends", CashFlowType.DIVIDEND)
    _emit("Withholding Tax", CashFlowType.WITHHOLDING_TAX)
    _emit("Interest", CashFlowType.INTEREST_RECEIVED)
    return out


def _parse_corp_actions(
    grouped: dict[str, dict],
    *,
    account_id: str,
    instrument_map: dict[str, InstrumentInfo],
    source: str,
    source_run_id: str,
    ingested_at: float,
) -> list[CorporateAction]:
    section = grouped.get("Corporate Actions")
    if section is None:
        return []
    headers = section["headers"]
    rows = section["rows"]
    out: list[CorporateAction] = []
    for cells in rows:
        d = _row_to_dict(headers, cells)
        symbol = d.get("Symbol", "").strip()
        if not symbol:
            continue
        info = instrument_map.get(symbol)
        if info is None or info.con_id is None:
            continue
        ex_date = _parse_csv_dt(d.get("Date/Time") or d.get("Report Date") or "") or ""
        ex_date_only = ex_date.split(" ")[0] if ex_date else ""
        description = d.get("Description") or ""
        action_type = CorporateActionType.OTHER
        desc_lower = description.lower()
        if "split" in desc_lower:
            action_type = CorporateActionType.SPLIT
        elif "spin" in desc_lower:
            action_type = CorporateActionType.SPINOFF
        elif "merg" in desc_lower:
            action_type = CorporateActionType.MERGER
        elif "rights" in desc_lower:
            action_type = CorporateActionType.RIGHTS

        out.append(
            CorporateAction(
                account_id=account_id,
                con_id=info.con_id,
                symbol=info.symbol,
                isin=info.isin,
                action_type=action_type,
                ex_date=ex_date_only,
                pay_date=None,
                ratio=None,
                cash_per_share=None,
                currency=d.get("Currency"),
                quantity_delta=_strip_num(d.get("Quantity")),
                cash_delta=_strip_num(d.get("Proceeds")),
                fx_rate_to_base=None,
                description=description,
                source=source,
                source_run_id=source_run_id,
                ingested_at=ingested_at,
            )
        )
    return out


# ---------- top-level entrypoint ----------


def parse_activity_statement_csv(
    path: str | Path,
    *,
    run_id: Optional[str] = None,
) -> FlexPullResult:
    """Parse one Activity Statement CSV into a FlexPullResult-shaped bundle.

    The result is consumed by ``ledger_store.write_pull_result`` exactly like
    a Flex Web Service pull, with ``source = activity_statement_csv`` flag.
    """
    p = Path(path).expanduser()
    raw = p.read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    pulled_at = time.time()
    if run_id is None:
        run_id = f"csv_{p.stem}_{int(pulled_at)}_{sha[:8]}"

    grouped = _group_by_section(p)
    account_id, base_currency = _extract_account(grouped)
    instruments, instrument_map = _extract_instruments(grouped)

    ingested_at = time.time()
    source = "activity_statement_csv"

    trades = _parse_trades(
        grouped,
        account_id=account_id,
        base_currency=base_currency,
        instrument_map=instrument_map,
        source=source,
        source_run_id=run_id,
        ingested_at=ingested_at,
    )
    positions = _parse_open_positions(
        grouped, account_id=account_id, instrument_map=instrument_map,
    )
    flows = _parse_cash_flows(
        grouped,
        account_id=account_id,
        source=source,
        source_run_id=run_id,
        ingested_at=ingested_at,
    )
    corp_actions = _parse_corp_actions(
        grouped,
        account_id=account_id,
        instrument_map=instrument_map,
        source=source,
        source_run_id=run_id,
        ingested_at=ingested_at,
    )

    period_label = ""
    statement = grouped.get("Statement")
    if statement is not None:
        for cells in statement["rows"]:
            d = _row_to_dict(statement["headers"], cells)
            if d.get("Field Name") == "Period":
                period_label = d.get("Field Value", "")
                break

    return FlexPullResult(
        run_id=run_id,
        query_id=0,  # CSV bootstrap has no Flex query id
        pulled_at=pulled_at,
        period_from=period_label or None,
        period_to=period_label or None,
        xml_path=str(p),
        xml_sha256=sha,
        trades=trades,
        corporate_actions=corp_actions,
        cash_flows=flows,
        positions=positions,
        fx_rates=[],
        instruments=instruments,
        status="ok",
        error_message=None,
    )
