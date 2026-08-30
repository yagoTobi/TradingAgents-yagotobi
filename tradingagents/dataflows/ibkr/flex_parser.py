"""Parse IBKR Flex Query XML into typed models.

Handles two query shapes:

- **Trade Confirmation Flex (TCF)** — emits ``<TradeConfirm>`` rows under
  ``FlexStatement/TradeConfirms``. One row per execution. Has ``ibExecID``,
  ``conid``, ``isin``, ``listingExchange``, ``fxRateToBase``, ``buySell``,
  ``openCloseIndicator``, ``lotID``.
- **Activity Flex** — multi-section. We extract:
    - ``Trades`` (cross-check of TCF; lossier without Audit Trail)
    - ``OpenPositions`` (broker-reported positions for reconciliation)
    - ``CashTransactions`` (deposits/withdrawals/interest/dividends/WHT)
    - ``CashReport`` (IBKR's OWN authoritative point-in-time ending cash, per
      currency plus a BASE_SUMMARY total — the source of truth for cash balance)
    - ``CorporateActions`` (splits/spinoffs/mergers/etc.)
    - ``ConversionRates`` (daily FX rates)
    - ``SecuritiesInfo`` (symbol → conid + ISIN map)

Parsing tolerates missing fields by emitting ``None``; element-level errors
are logged and skipped rather than aborting the pull.
"""

from __future__ import annotations

import logging
import time
import zlib
from xml.etree import ElementTree as ET

from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    CashFlow,
    CashFlowType,
    CashReportEntry,
    CorporateAction,
    CorporateActionType,
    EquitySummary,
    FlexPullResult,
    FxRate,
    InstrumentInfo,
    NavChange,
    OpenClose,
    Position,
    TradeRow,
)

logger = logging.getLogger(__name__)


# ---------- low-level helpers ----------


def _get(elem: ET.Element, attr: str) -> str | None:
    v = elem.get(attr)
    if v is None:
        return None
    v = v.strip()
    if v == "" or v == "--":
        return None
    return v


def _get_float(elem: ET.Element, attr: str) -> float | None:
    raw = _get(elem, attr)
    if raw is None:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _first_float(elem: ET.Element, *attrs: str) -> float | None:
    """Return the first present numeric attribute, preserving an exact zero."""
    for attr in attrs:
        value = _get_float(elem, attr)
        if value is not None:
            return value
    return None


def _get_int(elem: ET.Element, attr: str) -> int | None:
    raw = _get(elem, attr)
    if raw is None:
        return None
    try:
        return int(raw)
    except ValueError:
        try:
            return int(float(raw))
        except ValueError:
            return None


def _parse_dt(elem: ET.Element, *attrs: str) -> str | None:
    """Pick first present attr, normalize to ISO 8601 best-effort.

    IBKR may emit ``yyyyMMdd;HHmmss`` or ``yyyy-MM-dd;HH:mm:ss`` depending on
    Flex query format settings. We collapse both to ``YYYY-MM-DD HH:MM:SS``.
    """
    for a in attrs:
        raw = _get(elem, a)
        if not raw:
            continue
        # Date-only forms (yyyyMMdd or yyyy-MM-dd)
        if ";" not in raw:
            if len(raw) == 8 and raw.isdigit():
                return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]}"
            return raw
        date_part, time_part = raw.split(";", 1)
        # Date
        if len(date_part) == 8 and date_part.isdigit():
            date_part = f"{date_part[0:4]}-{date_part[4:6]}-{date_part[6:8]}"
        # Time
        if len(time_part) == 6 and time_part.isdigit():
            time_part = f"{time_part[0:2]}:{time_part[2:4]}:{time_part[4:6]}"
        return f"{date_part} {time_part}"
    return None


def _account_id(stmt: ET.Element) -> str:
    """Activity & TCF both expose accountId on FlexStatement element."""
    aid = stmt.get("accountId")
    if not aid:
        # Fallback: scan first row that carries accountId
        for child in stmt.iter():
            v = child.get("accountId")
            if v:
                return v
        raise ValueError("Could not determine accountId from Flex XML")
    return aid


# ---------- Trade parsing ----------


def _trade_element_to_row(
    elem: ET.Element,
    *,
    base_currency: str,
    source: str,
    source_run_id: str,
    ingested_at: float,
    confirmation: bool,
) -> TradeRow | None:
    """Parse a TCF ``TradeConfirm`` or Activity ``Trade`` with shared aliases."""
    element_name = "TradeConfirm" if confirmation else "Trade"
    try:
        account_id = _get(elem, "accountId") or ""
        # ``tradeID`` is shared by TCF and Activity Flex for the same execution;
        # their ``ibExecID`` representations differ.  Prefer the shared id so
        # the ledger's (account_id, ib_exec_id) key deduplicates cross-query rows.
        ib_exec_id = (
            _get(elem, "tradeID")
            or _get(elem, "ibExecID")
            or _get(elem, "transactionID")
            or ""
        )
        con_id = _get_int(elem, "conid")
        symbol = _get(elem, "symbol") or ""
        if not (account_id and ib_exec_id and con_id is not None and symbol):
            logger.debug("Skipping %s with missing keys: %s", element_name, elem.attrib)
            return None
        qty = _get_float(elem, "quantity")
        price = (
            _get_float(elem, "price")
            if confirmation
            else _first_float(elem, "tradePrice", "price")
        )
        if qty is None or price is None:
            return None

        buy_sell_raw = (_get(elem, "buySell") or "").upper()
        if confirmation and buy_sell_raw == "BUY":
            buy_sell = BuySell.BUY
        elif confirmation and buy_sell_raw == "SELL":
            buy_sell = BuySell.SELL
            if qty > 0:
                qty = -qty  # IBKR sometimes emits unsigned magnitude on SELL
        else:
            if buy_sell_raw == "SELL" and qty > 0:
                qty = -qty
            buy_sell = BuySell.BUY if qty >= 0 else BuySell.SELL

        oc_raw = _get(elem, "openCloseIndicator")
        open_close = OpenClose(oc_raw) if oc_raw in ("O", "C") else None

        return TradeRow(
            account_id=account_id,
            ib_exec_id=ib_exec_id,
            ib_order_id=_get(elem, "ibOrderID") or _get(elem, "orderID"),
            con_id=con_id,
            symbol=symbol,
            isin=_get(elem, "isin"),
            asset_class=AssetClass.from_ibkr(_get(elem, "assetCategory")),
            listing_exchange=_get(elem, "listingExchange"),
            executing_exchange=_get(elem, "exchange"),
            currency=_get(elem, "currency") or base_currency,
            base_currency=base_currency,
            quantity_signed=qty,
            trade_price=price,
            proceeds=_get_float(elem, "proceeds") or 0.0,
            ib_commission=_get_float(elem, "ibCommission") or 0.0,
            taxes=_get_float(elem, "taxes") or 0.0,
            other_fees=0.0,
            fx_rate_to_base=_get_float(elem, "fxRateToBase") or 1.0,
            trade_dt=_parse_dt(elem, "dateTime", "tradeDate") or "",
            settle_dt=_parse_dt(elem, "settleDate"),
            order_dt=_parse_dt(elem, "orderTime"),
            open_close=open_close,
            lot_id=_get(elem, "lotID"),
            buy_sell=buy_sell,
            notes=_get(elem, "code") or _get(elem, "notes"),
            source=source,
            source_run_id=source_run_id,
            ingested_at=ingested_at,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(
            "Failed to parse %s: %s (attribs=%s)",
            element_name,
            e,
            elem.attrib,
        )
        return None


def _open_position_to_model(elem: ET.Element) -> Position | None:
    try:
        account_id = _get(elem, "accountId") or ""
        con_id = _get_int(elem, "conid")
        symbol = _get(elem, "symbol") or ""
        if not (account_id and con_id is not None and symbol):
            return None
        qty = _get_float(elem, "position") or _get_float(elem, "quantity") or 0.0
        report_date = _parse_dt(elem, "reportDate")
        # Normalise to YYYY-MM-DD; reportDate is date-only in practice.
        if report_date and " " in report_date:
            report_date = report_date.split(" ")[0]
        return Position(
            account_id=account_id,
            con_id=con_id,
            symbol=symbol,
            asset_class=AssetClass.from_ibkr(_get(elem, "assetCategory")),
            currency=_get(elem, "currency") or "",
            quantity=qty,
            cost_price=_get_float(elem, "costBasisPrice"),
            cost_basis=_get_float(elem, "costBasisMoney"),
            close_price=_first_float(elem, "markPrice", "closePrice"),
            market_value=_first_float(elem, "positionValue", "value"),
            unrealized_pnl=_first_float(
                elem,
                "fifoPnlUnrealized",
                "unrealizedPnl",
            ),
            fx_rate_to_base=_get_float(elem, "fxRateToBase"),
            level_of_detail=_get(elem, "levelOfDetail"),
            report_date=report_date,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to parse OpenPosition: %s", e)
        return None


def _classify_cash_flow(t: str | None, description: str | None) -> CashFlowType:
    desc = (description or "").lower()
    raw = (t or "").lower()
    if "deposit" in raw or "deposit" in desc:
        return CashFlowType.DEPOSIT
    if "withdraw" in raw or "withdraw" in desc:
        return CashFlowType.WITHDRAWAL
    if "interest" in raw or "interest" in desc:
        return CashFlowType.INTEREST_RECEIVED
    if "withholding" in raw or "withholding" in desc:
        return CashFlowType.WITHHOLDING_TAX
    if "dividend" in raw or "dividend" in desc:
        return CashFlowType.DIVIDEND
    if "fee" in raw or "fee" in desc:
        return CashFlowType.FEE
    if "transfer" in raw or "transfer" in desc:
        return CashFlowType.TRANSFER
    return CashFlowType.OTHER


def _cash_tx_to_flow(
    elem: ET.Element,
    *,
    source: str,
    source_run_id: str,
    ingested_at: float,
) -> CashFlow | None:
    try:
        account_id = _get(elem, "accountId") or ""
        amount = _get_float(elem, "amount")
        if not account_id or amount is None:
            return None
        flow_dt = _parse_dt(elem, "dateTime", "settleDate", "reportDate") or ""
        currency = _get(elem, "currency") or ""
        type_raw = _get(elem, "type")
        description = _get(elem, "description")
        flow_type = _classify_cash_flow(type_raw, description)
        native_id = _get(elem, "transactionID")
        from tradingagents.storage.ledger_store import make_cash_flow_id

        return CashFlow(
            account_id=account_id,
            flow_id=make_cash_flow_id(account_id, currency, flow_dt, amount, flow_type, native_id),
            currency=currency,
            amount=amount,
            flow_type=flow_type,
            flow_dt=flow_dt,
            description=description,
            fx_rate_to_base=_get_float(elem, "fxRateToBase"),
            source=source,
            source_run_id=source_run_id,
            ingested_at=ingested_at,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to parse CashTransaction: %s", e)
        return None


def _cash_report_to_model(
    elem: ET.Element,
    *,
    source: str,
    source_run_id: str,
    ingested_at: float,
) -> CashReportEntry | None:
    """Parse one ``<CashReportCurrency>`` into a :class:`CashReportEntry`.

    Extracts ``endingCash`` specifically — the point-in-time ending balance,
    NOT ``startingCash`` or the many transaction-flow breakdown attributes IBKR
    also emits on the row. ``currency`` is a native ISO code or the sentinel
    ``BASE_SUMMARY`` (whose ``endingCash`` is the base-currency account total).
    ``toDate`` is normalised to ``YYYY-MM-DD`` and used as the snapshot as-of
    date. Rows missing an account, currency, or ``endingCash`` are skipped.
    """
    try:
        account_id = _get(elem, "accountId") or ""
        currency = _get(elem, "currency") or ""
        ending_cash = _get_float(elem, "endingCash")
        if not account_id or not currency or ending_cash is None:
            return None
        as_of = _parse_dt(elem, "toDate", "reportDate") or ""
        as_of_date = as_of.split(" ")[0] if as_of else ""
        return CashReportEntry(
            account_id=account_id,
            currency=currency,
            ending_cash=ending_cash,
            as_of_date=as_of_date,
            source=source,
            source_run_id=source_run_id,
            ingested_at=ingested_at,
            level_of_detail=_get(elem, "levelOfDetail"),
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to parse CashReportCurrency: %s", e)
        return None


def _equity_summary_to_model(
    elem: ET.Element,
    *,
    source_run_id: str,
    ingested_at: float,
) -> EquitySummary | None:
    """Parse IBKR's base-currency account NAV for one report date."""
    try:
        account_id = _get(elem, "accountId") or ""
        currency = _get(elem, "currency") or ""
        report_date = _parse_dt(elem, "reportDate") or ""
        total = _get_float(elem, "total")
        if not account_id or not currency or not report_date or total is None:
            return None
        cash = _get_float(elem, "cash") or 0.0
        stock = _get_float(elem, "stock") or 0.0
        funds = _get_float(elem, "funds") or 0.0
        bonds = _get_float(elem, "bonds") or 0.0
        options = _get_float(elem, "options") or 0.0
        dividend_accruals = _get_float(elem, "dividendAccruals") or 0.0
        interest_accruals = _get_float(elem, "interestAccruals") or 0.0
        explicit = (
            cash
            + stock
            + funds
            + bonds
            + options
            + dividend_accruals
            + interest_accruals
        )
        return EquitySummary(
            account_id=account_id,
            currency=currency,
            report_date=report_date.split(" ")[0],
            cash=cash,
            stock=stock,
            funds=funds,
            dividend_accruals=dividend_accruals,
            interest_accruals=interest_accruals,
            total=total,
            source_run_id=source_run_id,
            ingested_at=ingested_at,
            bonds=bonds,
            options=options,
            other=total - explicit,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to parse EquitySummaryByReportDateInBase: %s", e)
        return None


def _classify_corp_action(t: str | None, description: str | None) -> CorporateActionType:
    raw = (t or "").lower()
    desc = (description or "").lower()
    if "split" in raw or "split" in desc:
        return CorporateActionType.SPLIT
    if "spinoff" in raw or "spin-off" in desc:
        return CorporateActionType.SPINOFF
    if "merger" in raw or "merg" in desc:
        return CorporateActionType.MERGER
    if "rights" in raw or "rights" in desc:
        return CorporateActionType.RIGHTS
    if "name" in raw and "change" in desc:
        return CorporateActionType.NAME_CHANGE
    if "stock dividend" in desc or "div_stock" in raw:
        return CorporateActionType.DIV_STOCK
    if "dividend" in raw or "dividend" in desc:
        return CorporateActionType.DIV_CASH
    return CorporateActionType.OTHER


def _corp_action_to_model(
    elem: ET.Element,
    *,
    source: str,
    source_run_id: str,
    ingested_at: float,
    instruments_by_symbol: dict[str, InstrumentInfo] | None = None,
) -> CorporateAction | None:
    try:
        account_id = _get(elem, "accountId") or ""
        symbol = _get(elem, "symbol") or ""
        instrument = (instruments_by_symbol or {}).get(symbol)
        con_id = _get_int(elem, "conid")
        if con_id is None and instrument is not None:
            con_id = instrument.con_id
        if con_id is None and symbol:
            # Performance-history Flex reports omit conid for corporate
            # actions. A deterministic negative surrogate preserves the row
            # without pretending it is an IBKR contract id.
            con_id = -(zlib.crc32(symbol.encode("utf-8")) or 1)
        if not (account_id and con_id is not None and symbol):
            return None
        ex_date = _parse_dt(elem, "dateTime", "reportDate") or ""
        # ex_date may include time; we want date only for the PK
        ex_date_only = ex_date.split(" ")[0] if ex_date else ""
        return CorporateAction(
            account_id=account_id,
            con_id=con_id,
            symbol=symbol,
            isin=_get(elem, "isin") or (instrument.isin if instrument else None),
            action_type=_classify_corp_action(
                _get(elem, "type"),
                _get(elem, "description") or _get(elem, "actionDescription"),
            ),
            ex_date=ex_date_only,
            pay_date=_parse_dt(elem, "settleDate"),
            ratio=None,
            cash_per_share=None,
            currency=_get(elem, "currency"),
            quantity_delta=_get_float(elem, "quantity"),
            cash_delta=_get_float(elem, "proceeds"),
            fx_rate_to_base=_get_float(elem, "fxRateToBase"),
            description=_get(elem, "description") or _get(elem, "actionDescription") or "",
            source=source,
            source_run_id=source_run_id,
            ingested_at=ingested_at,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to parse CorporateAction: %s", e)
        return None


def _nav_change_to_model(
    elem: ET.Element,
    *,
    source_run_id: str,
    ingested_at: float,
) -> NavChange | None:
    """Parse one official ``ChangeInNAV`` period decomposition."""
    try:
        account_id = _get(elem, "accountId") or ""
        currency = _get(elem, "currency") or ""
        period_from = _parse_dt(elem, "fromDate") or ""
        period_to = _parse_dt(elem, "toDate") or ""
        starting_value = _get_float(elem, "startingValue")
        ending_value = _get_float(elem, "endingValue")
        if not (
            account_id
            and currency
            and period_from
            and period_to
            and starting_value is not None
            and ending_value is not None
        ):
            return None

        def n(attr: str) -> float:
            return _get_float(elem, attr) or 0.0

        return NavChange(
            account_id=account_id,
            currency=currency,
            period_from=period_from.split(" ")[0],
            period_to=period_to.split(" ")[0],
            starting_value=starting_value,
            ending_value=ending_value,
            twr=_get_float(elem, "twr"),
            deposits_withdrawals=n("depositsWithdrawals"),
            mtm=n("mtm"),
            realized=n("realized"),
            change_in_unrealized=n("changeInUnrealized"),
            dividends=n("dividends"),
            interest=n("interest"),
            withholding_tax=n("withholdingTax"),
            commissions=n("commissions"),
            transaction_tax=n("transactionTax"),
            other_fees=n("otherFees") + n("brokerFees") + n("advisorFees") + n("clientFees"),
            fx_translation=n("fxTranslation"),
            change_in_dividend_accruals=n("changeInDividendAccruals"),
            change_in_interest_accruals=n("changeInInterestAccruals"),
            other=n("other") + n("otherIncome"),
            source_run_id=source_run_id,
            ingested_at=ingested_at,
            raw_fields=dict(elem.attrib),
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to parse ChangeInNAV: %s", e)
        return None


def _conversion_rate_to_model(elem: ET.Element, base_currency: str) -> FxRate | None:
    try:
        date = _parse_dt(elem, "reportDate", "date")
        currency = _get(elem, "fromCurrency") or _get(elem, "currency")
        rate = _get_float(elem, "rate")
        if not (date and currency and rate is not None):
            return None
        date_only = date.split(" ")[0]
        return FxRate(date=date_only, currency=currency, base_currency=base_currency, rate=rate)
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to parse ConversionRate: %s", e)
        return None


def _sec_info_to_model(elem: ET.Element) -> InstrumentInfo | None:
    try:
        symbol = _get(elem, "symbol")
        con_id = _get_int(elem, "conid")
        if not symbol:
            return None
        return InstrumentInfo(
            symbol=symbol,
            asset_class=AssetClass.from_ibkr(_get(elem, "assetCategory")),
            description=_get(elem, "description"),
            con_id=con_id,
            isin=_get(elem, "isin"),
            listing_exchange=_get(elem, "listingExchange"),
            multiplier=_get_float(elem, "multiplier"),
        )
    except Exception as e:  # noqa: BLE001
        logger.warning("Failed to parse SecuritiesInfo: %s", e)
        return None


# ---------- top-level entrypoints ----------


def _detect_base_currency(stmt: ET.Element) -> str:
    """Activity Flex puts AccountInformation as a child; TCF rarely does."""
    info = stmt.find("AccountInformation")
    if info is not None:
        bc = info.get("currency") or info.get("baseCurrency")
        if bc:
            return bc
    # Fallback: most-frequent currency on TradeConfirms (keeps TCF working
    # without AccountInformation; default EUR for our setup).
    return stmt.get("baseCurrency") or "EUR"


def parse_tcf_xml(
    xml_bytes: bytes,
    *,
    run_id: str,
    query_id: int,
    pulled_at: float,
    xml_path: str,
    xml_sha256: str,
) -> FlexPullResult:
    root = ET.fromstring(xml_bytes)
    result = FlexPullResult(
        run_id=run_id,
        query_id=query_id,
        pulled_at=pulled_at,
        period_from=root.get("fromDate"),
        period_to=root.get("toDate"),
        xml_path=xml_path,
        xml_sha256=xml_sha256,
    )

    ingested_at = time.time()
    source = "flex_tcf"

    for stmt in root.iter("FlexStatement"):
        base_currency = _detect_base_currency(stmt)
        if result.period_from is None:
            result.period_from = stmt.get("fromDate") or stmt.get("period")
            result.period_to = stmt.get("toDate")
        for elem in stmt.iter("TradeConfirm"):
            row = _trade_element_to_row(
                elem,
                base_currency=base_currency,
                source=source,
                source_run_id=run_id,
                ingested_at=ingested_at,
                confirmation=True,
            )
            if row is not None:
                result.trades.append(row)
        for elem in stmt.iter("SecurityInfo"):
            info = _sec_info_to_model(elem)
            if info is not None:
                result.instruments.append(info)
    return result


def parse_activity_xml(
    xml_bytes: bytes,
    *,
    run_id: str,
    query_id: int,
    pulled_at: float,
    xml_path: str,
    xml_sha256: str,
) -> FlexPullResult:
    root = ET.fromstring(xml_bytes)
    result = FlexPullResult(
        run_id=run_id,
        query_id=query_id,
        pulled_at=pulled_at,
        period_from=root.get("fromDate"),
        period_to=root.get("toDate"),
        xml_path=xml_path,
        xml_sha256=xml_sha256,
    )

    ingested_at = time.time()
    source = "flex_activity"

    for stmt in root.iter("FlexStatement"):
        base_currency = _detect_base_currency(stmt)
        if result.period_from is None:
            result.period_from = stmt.get("fromDate") or stmt.get("period")
            result.period_to = stmt.get("toDate")

        instruments_by_symbol: dict[str, InstrumentInfo] = {}
        for elem in stmt.iter("SecurityInfo"):
            info = _sec_info_to_model(elem)
            if info is not None:
                result.instruments.append(info)
                instruments_by_symbol[info.symbol] = info

        for elem in stmt.iter("Trade"):
            row = _trade_element_to_row(
                elem,
                base_currency=base_currency,
                source=source,
                source_run_id=run_id,
                ingested_at=ingested_at,
                confirmation=False,
            )
            if row is not None:
                result.trades.append(row)

        for elem in stmt.iter("OpenPosition"):
            pos = _open_position_to_model(elem)
            if pos is not None:
                result.positions.append(pos)

        for elem in stmt.iter("CashTransaction"):
            flow = _cash_tx_to_flow(
                elem, source=source, source_run_id=run_id, ingested_at=ingested_at,
            )
            if flow is not None:
                result.cash_flows.append(flow)

        for elem in stmt.iter("CashReportCurrency"):
            entry = _cash_report_to_model(
                elem, source=source, source_run_id=run_id, ingested_at=ingested_at,
            )
            if entry is not None:
                result.cash_reports.append(entry)

        for elem in stmt.iter("EquitySummaryByReportDateInBase"):
            summary = _equity_summary_to_model(
                elem,
                source_run_id=run_id,
                ingested_at=ingested_at,
            )
            if summary is not None:
                result.equity_summaries.append(summary)

        for elem in stmt.iter("CorporateAction"):
            ca = _corp_action_to_model(
                elem,
                source=source,
                source_run_id=run_id,
                ingested_at=ingested_at,
                instruments_by_symbol=instruments_by_symbol,
            )
            if ca is not None:
                result.corporate_actions.append(ca)

        for elem in stmt.iter("ConversionRate"):
            rate = _conversion_rate_to_model(elem, base_currency)
            if rate is not None:
                result.fx_rates.append(rate)

        for elem in stmt.iter("ChangeInNAV"):
            change = _nav_change_to_model(
                elem,
                source_run_id=run_id,
                ingested_at=ingested_at,
            )
            if change is not None:
                result.nav_changes.append(change)

    return result
