"""Parser tests for IBKR Flex XML (TCF + Activity).

These are unit tests over synthetic XML fixtures — no network, no real
account data. They cover the contract that downstream ledger writes
depend on: typed-model shape, signed-quantity coercion, date
normalisation, classification of cash flows / corporate actions, and
silent-skip of malformed rows.
"""
from __future__ import annotations

import pytest

from tradingagents.dataflows.ibkr import flex_parser
from tradingagents.dataflows.ibkr.models import (
    AssetClass,
    BuySell,
    CashFlowType,
    CorporateActionType,
    OpenClose,
)


def _tcf_xml(trade_attrs: str = "", account_attrs: str = "") -> bytes:
    return f"""<?xml version="1.0"?>
<FlexQueryResponse>
  <FlexStatements count="1">
    <FlexStatement accountId="U12345" baseCurrency="EUR" {account_attrs}>
      <AccountInformation accountId="U12345" currency="EUR"/>
      <TradeConfirms>
        <TradeConfirm
            accountId="U12345"
            ibExecID="EX-1"
            ibOrderID="ORD-1"
            conid="265598"
            symbol="AAPL"
            isin="US0378331005"
            assetCategory="STK"
            listingExchange="NASDAQ"
            exchange="NASDAQ"
            currency="USD"
            quantity="10"
            price="150.0"
            proceeds="-1500.0"
            ibCommission="-1.0"
            taxes="0"
            fxRateToBase="0.92"
            dateTime="20260424;143015"
            settleDate="20260426"
            buySell="BUY"
            openCloseIndicator="O"
            lotID="LOT-1"
            {trade_attrs}/>
      </TradeConfirms>
    </FlexStatement>
  </FlexStatements>
</FlexQueryResponse>""".encode()


@pytest.mark.unit
def test_tcf_parses_one_trade_with_full_fields():
    result = flex_parser.parse_tcf_xml(
        _tcf_xml(),
        run_id="run-1", query_id=111, pulled_at=1.0,
        xml_path="/tmp/x.xml", xml_sha256="deadbeef",
    )
    assert len(result.trades) == 1
    t = result.trades[0]
    assert t.account_id == "U12345"
    assert t.ib_exec_id == "EX-1"
    assert t.ib_order_id == "ORD-1"
    assert t.con_id == 265598
    assert t.symbol == "AAPL"
    assert t.isin == "US0378331005"
    assert t.asset_class == AssetClass.STK
    assert t.currency == "USD"
    assert t.base_currency == "EUR"
    assert t.quantity_signed == 10.0
    assert t.trade_price == 150.0
    assert t.fx_rate_to_base == 0.92
    assert t.buy_sell == BuySell.BUY
    assert t.open_close == OpenClose.OPEN
    assert t.lot_id == "LOT-1"
    # Date normalised from yyyyMMdd;HHmmss
    assert t.trade_dt == "2026-04-24 14:30:15"
    assert t.settle_dt == "2026-04-26"
    assert t.source == "flex_tcf"
    assert t.source_run_id == "run-1"


@pytest.mark.unit
def test_tcf_sell_with_positive_qty_is_signed_negative():
    """IBKR sometimes emits unsigned magnitude on SELL; parser must sign it."""
    xml = _tcf_xml().replace(b'quantity="10"', b'quantity="5"').replace(
        b'buySell="BUY"', b'buySell="SELL"'
    )
    result = flex_parser.parse_tcf_xml(
        xml, run_id="r", query_id=1, pulled_at=0.0,
        xml_path="x", xml_sha256="",
    )
    t = result.trades[0]
    assert t.quantity_signed == -5.0
    assert t.buy_sell == BuySell.SELL


@pytest.mark.unit
def test_tcf_missing_required_fields_is_skipped_not_raised():
    """Malformed TradeConfirm should drop silently — pull-level robustness."""
    xml = _tcf_xml().replace(b'conid="265598"', b'conid=""')
    result = flex_parser.parse_tcf_xml(
        xml, run_id="r", query_id=1, pulled_at=0.0, xml_path="x", xml_sha256="",
    )
    assert result.trades == []


@pytest.mark.unit
def test_tcf_dash_treated_as_null():
    xml = _tcf_xml().replace(b'isin="US0378331005"', b'isin="--"')
    result = flex_parser.parse_tcf_xml(
        xml, run_id="r", query_id=1, pulled_at=0.0, xml_path="x", xml_sha256="",
    )
    assert result.trades[0].isin is None


@pytest.mark.unit
def test_tcf_and_activity_use_shared_trade_id_for_cross_query_deduplication():
    tcf = flex_parser.parse_tcf_xml(
        _tcf_xml(trade_attrs='tradeID="1554499539"'),
        run_id="tcf",
        query_id=1,
        pulled_at=0.0,
        xml_path="tcf.xml",
        xml_sha256="",
    )
    activity_xml = _activity_xml().replace(
        b'ibExecID="A-1"',
        b'ibExecID="A-1" tradeID="1554499539"',
    )
    activity = flex_parser.parse_activity_xml(
        activity_xml,
        run_id="activity",
        query_id=2,
        pulled_at=0.0,
        xml_path="activity.xml",
        xml_sha256="",
    )

    assert tcf.trades[0].ib_exec_id == "1554499539"
    assert activity.trades[0].ib_exec_id == "1554499539"


@pytest.mark.unit
def test_activity_trade_aliases_share_the_common_parser():
    xml = (
        _activity_xml()
        .replace(b'ibExecID="A-1"', b'transactionID="TX-TRADE"')
        .replace(b'tradePrice="100.0"', b'price="101.0"')
    )
    result = flex_parser.parse_activity_xml(
        xml,
        run_id="activity-aliases",
        query_id=2,
        pulled_at=0.0,
        xml_path="activity.xml",
        xml_sha256="",
    )

    trade = result.trades[0]
    assert trade.ib_exec_id == "TX-TRADE"
    assert trade.trade_price == 101.0


def _activity_xml() -> bytes:
    return b"""<?xml version="1.0"?>
<FlexQueryResponse>
  <FlexStatements count="1">
    <FlexStatement accountId="U12345" fromDate="20260101" toDate="20260424">
      <AccountInformation accountId="U12345" currency="EUR"/>
      <Trades>
        <Trade
            accountId="U12345"
            ibExecID="A-1"
            conid="265598"
            symbol="AAPL"
            assetCategory="Stocks"
            currency="USD"
            quantity="3"
            tradePrice="100.0"
            proceeds="-300.0"
            ibCommission="-1.0"
            fxRateToBase="0.9"
            dateTime="2026-02-15;103000"
            buySell="BUY"
            openCloseIndicator="O"/>
      </Trades>
      <OpenPositions>
        <OpenPosition
            accountId="U12345"
            conid="265598"
            symbol="AAPL"
            assetCategory="Stocks"
            currency="USD"
            position="3"
            costBasisPrice="100.5"
            costBasisMoney="301.5"
            markPrice="120"
            positionValue="360"
            fifoPnlUnrealized="58.5"
            fxRateToBase="0.9"
            levelOfDetail="SUMMARY"
            reportDate="2026-04-24"/>
        <OpenPosition
            accountId="U12345"
            conid="265598"
            symbol="AAPL"
            assetCategory="Stocks"
            currency="USD"
            position="3"
            reportDate="2026-04-23"/>
      </OpenPositions>
      <CashTransactions>
        <CashTransaction
            accountId="U12345"
            currency="EUR"
            amount="500.0"
            type="Deposits/Withdrawals"
            description="EUR DEPOSIT"
            dateTime="2026-03-01"
            transactionID="TX-1"/>
        <CashTransaction
            accountId="U12345"
            currency="USD"
            amount="-12.5"
            type="Withholding Tax"
            description="AAPL WHT"
            dateTime="2026-03-15"
            fxRateToBase="0.9"
            transactionID="TX-2"/>
      </CashTransactions>
      <CorporateActions>
        <CorporateAction
            accountId="U12345"
            conid="265598"
            symbol="AAPL"
            type="Forward Split"
            description="AAPL 4:1 FORWARD SPLIT"
            dateTime="2026-02-01"/>
      </CorporateActions>
      <ConversionRates>
        <ConversionRate fromCurrency="USD" rate="0.91" reportDate="2026-04-24"/>
      </ConversionRates>
      <SecuritiesInfo>
        <SecurityInfo conid="265598" symbol="AAPL" assetCategory="Stocks"
                      isin="US0378331005" listingExchange="NASDAQ"/>
      </SecuritiesInfo>
    </FlexStatement>
  </FlexStatements>
</FlexQueryResponse>"""


@pytest.mark.unit
def test_activity_parses_all_sections():
    r = flex_parser.parse_activity_xml(
        _activity_xml(),
        run_id="run-act", query_id=222, pulled_at=2.0,
        xml_path="/tmp/a.xml", xml_sha256="ff",
    )
    assert len(r.trades) == 1
    assert r.trades[0].asset_class == AssetClass.STK  # "Stocks" maps to STK
    assert r.trades[0].source == "flex_activity"
    assert r.trades[0].trade_dt == "2026-02-15 10:30:00"

    # OpenPositions: both rows kept; reconciler filters by report_date later
    assert len(r.positions) == 2
    dates = {p.report_date for p in r.positions}
    assert dates == {"2026-04-24", "2026-04-23"}
    current = next(p for p in r.positions if p.report_date == "2026-04-24")
    assert current.market_value == 360.0
    assert current.unrealized_pnl == 58.5
    assert current.fx_rate_to_base == 0.9
    assert current.level_of_detail == "SUMMARY"

    # CashTransactions: deposit + withholding tax
    types = {f.flow_type for f in r.cash_flows}
    assert CashFlowType.DEPOSIT in types
    assert CashFlowType.WITHHOLDING_TAX in types

    # CorporateActions: forward split classified
    assert len(r.corporate_actions) == 1
    assert r.corporate_actions[0].action_type == CorporateActionType.SPLIT

    # ConversionRates: date stripped to YYYY-MM-DD; base=EUR from AccountInfo
    assert len(r.fx_rates) == 1
    fx = r.fx_rates[0]
    assert fx.date == "2026-04-24"
    assert fx.currency == "USD"
    assert fx.base_currency == "EUR"
    assert fx.rate == 0.91

    # SecuritiesInfo
    assert len(r.instruments) == 1
    assert r.instruments[0].con_id == 265598


@pytest.mark.unit
def test_activity_parses_base_currency_equity_summary():
    xml = _activity_xml().replace(
        b"<OpenPositions>",
        b"""<EquitySummaryInBase>
        <EquitySummaryByReportDateInBase
            accountId="U12345"
            currency="EUR"
            reportDate="20260424"
            cash="500"
            stock="360"
            funds="40"
            dividendAccruals="5"
            interestAccruals="2"
            total="907"/>
      </EquitySummaryInBase>
      <OpenPositions>""",
    )
    result = flex_parser.parse_activity_xml(
        xml,
        run_id="run-summary",
        query_id=222,
        pulled_at=2.0,
        xml_path="/tmp/a.xml",
        xml_sha256="ff",
    )

    assert len(result.equity_summaries) == 1
    summary = result.equity_summaries[0]
    assert summary.report_date == "2026-04-24"
    assert summary.currency == "EUR"
    assert summary.cash == 500.0
    assert summary.stock == 360.0
    assert summary.funds == 40.0
    assert summary.dividend_accruals == 5.0
    assert summary.interest_accruals == 2.0
    assert summary.total == 907.0


@pytest.mark.unit
def test_activity_parses_official_nav_change_and_unallocated_equity():
    xml = _activity_xml().replace(
        b"<OpenPositions>",
        b"""<ChangeInNAV>
        <ChangeInNAV accountId="U12345" currency="EUR"
          fromDate="20260101" toDate="20260424"
          startingValue="1000" endingValue="1220" twr="12.5"
          depositsWithdrawals="100" mtm="90" realized="2"
          changeInUnrealized="3" dividends="20" interest="4"
          withholdingTax="-2" commissions="-1" transactionTax="-0.5"
          otherFees="-0.25" fxTranslation="1.5"
          changeInDividendAccruals="2"
          changeInInterestAccruals="0.25" other="0"/>
      </ChangeInNAV>
      <EquitySummaryInBase>
        <EquitySummaryByReportDateInBase
          accountId="U12345" currency="EUR" reportDate="20260424"
          cash="500" stock="600" funds="50" bonds="25" options="10"
          total="1190"/>
      </EquitySummaryInBase>
      <OpenPositions>""",
    )
    result = flex_parser.parse_activity_xml(
        xml,
        run_id="run-performance",
        query_id=1619916,
        pulled_at=2.0,
        xml_path="/tmp/performance.xml",
        xml_sha256="ff",
    )

    assert len(result.nav_changes) == 1
    change = result.nav_changes[0]
    assert change.period_from == "2026-01-01"
    assert change.period_to == "2026-04-24"
    assert change.twr == 12.5
    assert change.deposits_withdrawals == 100
    assert change.dividends == 20
    assert change.raw_fields["endingValue"] == "1220"

    summary = result.equity_summaries[0]
    assert summary.bonds == 25
    assert summary.options == 10
    assert summary.other == 5


@pytest.mark.unit
def test_activity_keeps_corporate_action_without_conid():
    xml = _activity_xml().replace(
        b'''<CorporateAction
            accountId="U12345"
            conid="265598"
            symbol="AAPL"
            type="Forward Split"
            description="AAPL 4:1 FORWARD SPLIT"
            dateTime="2026-02-01"/>''',
        b'''<CorporateAction
            accountId="U12345"
            symbol="AAPL"
            type="RS"
            actionDescription="AAPL SPLIT 1 FOR 4"
            dateTime="2026-02-01"/>''',
    )
    result = flex_parser.parse_activity_xml(
        xml,
        run_id="run-ca",
        query_id=1619916,
        pulled_at=2.0,
        xml_path="/tmp/performance.xml",
        xml_sha256="ff",
    )

    assert len(result.corporate_actions) == 1
    action = result.corporate_actions[0]
    # The action omits conid, but SecuritiesInfo supplies it.
    assert action.con_id == 265598
    assert action.description == "AAPL SPLIT 1 FOR 4"
    assert action.isin == "US0378331005"


@pytest.mark.unit
def test_activity_preserves_zero_unrealized_pnl():
    xml = _activity_xml().replace(
        b'fifoPnlUnrealized="58.5"',
        b'fifoPnlUnrealized="0"',
    )
    r = flex_parser.parse_activity_xml(
        xml,
        run_id="run-zero",
        query_id=222,
        pulled_at=2.0,
        xml_path="/tmp/a.xml",
        xml_sha256="ff",
    )

    current = next(p for p in r.positions if p.report_date == "2026-04-24")
    assert current.unrealized_pnl == 0.0


def _cash_report_xml() -> bytes:
    """<CashReport> block mirroring the real pull (account U12126276, 2026-08-05)."""
    return b"""<?xml version="1.0"?>
<FlexQueryResponse>
  <FlexStatements count="1">
    <FlexStatement accountId="U12126276" fromDate="20260805" toDate="20260805">
      <AccountInformation accountId="U12126276" currency="EUR"/>
      <CashReport>
        <CashReportCurrency accountId="U12126276" currency="BASE_SUMMARY"
            levelOfDetail="BaseCurrency" fromDate="20260805" toDate="20260805"
            startingCash="1375888.591620397" brokerInterest="2076.87358"
            otherFees="-0.38" fxTranslationGainLoss="-27.77177678"
            endingCash="1377937.313423621" endingSettledCash="1377937.313423621"/>
        <CashReportCurrency accountId="U12126276" currency="EUR"
            levelOfDetail="Currency" fromDate="20260805" toDate="20260805"
            startingCash="1360837.330049434" brokerInterest="1966.95"
            otherFees="-0.38" endingCash="1362803.900049434"
            endingSettledCash="1362803.900049434"/>
        <CashReportCurrency accountId="U12126276" currency="USD"
            levelOfDetail="Currency" fromDate="20260805" toDate="20260805"
            startingCash="17357.360485" brokerInterest="127"
            endingCash="17484.360485" endingSettledCash="17484.360485"/>
      </CashReport>
    </FlexStatement>
  </FlexStatements>
</FlexQueryResponse>"""


@pytest.mark.unit
def test_activity_parses_cash_report_ending_cash():
    r = flex_parser.parse_activity_xml(
        _cash_report_xml(),
        run_id="run-cr", query_id=333, pulled_at=3.0,
        xml_path="/tmp/cr.xml", xml_sha256="ab",
    )
    assert len(r.cash_reports) == 3
    by = {e.currency: e for e in r.cash_reports}

    assert by["BASE_SUMMARY"].ending_cash == pytest.approx(1377937.313423621)
    assert by["BASE_SUMMARY"].level_of_detail == "BaseCurrency"
    # endingCash, NOT startingCash: the fixture's starting values differ, so a
    # parser reading the wrong attribute would fail here (task MUST-DO guard).
    assert by["EUR"].ending_cash == pytest.approx(1362803.900049434)
    assert by["EUR"].level_of_detail == "Currency"
    assert by["USD"].ending_cash == pytest.approx(17484.360485)

    assert all(e.as_of_date == "2026-08-05" for e in r.cash_reports)
    assert all(e.account_id == "U12126276" for e in r.cash_reports)
    assert all(e.source == "flex_activity" for e in r.cash_reports)
    assert all(e.source_run_id == "run-cr" for e in r.cash_reports)


@pytest.mark.unit
def test_activity_without_cash_report_yields_empty_list():
    r = flex_parser.parse_activity_xml(
        _activity_xml(),
        run_id="run-act", query_id=222, pulled_at=2.0,
        xml_path="/tmp/a.xml", xml_sha256="ff",
    )
    assert r.cash_reports == []


@pytest.mark.unit
def test_cash_report_row_missing_ending_cash_is_skipped():
    xml = b"""<?xml version="1.0"?>
<FlexQueryResponse>
  <FlexStatements count="1">
    <FlexStatement accountId="U1" fromDate="20260805" toDate="20260805">
      <CashReport>
        <CashReportCurrency accountId="U1" currency="EUR"
            levelOfDetail="Currency" toDate="20260805"/>
        <CashReportCurrency accountId="U1" currency="USD"
            levelOfDetail="Currency" toDate="20260805" endingCash="99.5"/>
      </CashReport>
    </FlexStatement>
  </FlexStatements>
</FlexQueryResponse>"""
    r = flex_parser.parse_activity_xml(
        xml, run_id="run-x", query_id=1, pulled_at=1.0,
        xml_path="/tmp/x.xml", xml_sha256="aa",
    )
    assert [e.currency for e in r.cash_reports] == ["USD"]
    assert r.cash_reports[0].ending_cash == pytest.approx(99.5)


@pytest.mark.unit
@pytest.mark.parametrize("desc,expected", [
    ("Cash Dividend", CashFlowType.DIVIDEND),
    ("Withholding Tax", CashFlowType.WITHHOLDING_TAX),
    ("Credit Interest", CashFlowType.INTEREST_RECEIVED),
    ("Commission Adjustment Fee", CashFlowType.FEE),
    ("Internal Transfer", CashFlowType.TRANSFER),
    ("Random Other Thing", CashFlowType.OTHER),
])
def test_classify_cash_flow_buckets(desc, expected):
    assert flex_parser._classify_cash_flow(None, desc) == expected


@pytest.mark.unit
@pytest.mark.parametrize("typ,desc,expected", [
    ("Forward Split", "", CorporateActionType.SPLIT),
    ("", "Spin-off Distribution", CorporateActionType.SPINOFF),
    ("Merger", "", CorporateActionType.MERGER),
    ("", "Stock Dividend", CorporateActionType.DIV_STOCK),
    ("", "Cash Dividend", CorporateActionType.DIV_CASH),
    ("Random", "Random", CorporateActionType.OTHER),
])
def test_classify_corp_action_buckets(typ, desc, expected):
    assert flex_parser._classify_corp_action(typ, desc) == expected


@pytest.mark.unit
def test_asset_class_maps_known_ibkr_strings():
    assert AssetClass.from_ibkr("Stocks") == AssetClass.STK
    assert AssetClass.from_ibkr("ETF") == AssetClass.ETF
    assert AssetClass.from_ibkr("Forex") == AssetClass.CASH
    assert AssetClass.from_ibkr(None) == AssetClass.OTHER
    assert AssetClass.from_ibkr("UnknownThing") == AssetClass.OTHER
