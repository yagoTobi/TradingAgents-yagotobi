from __future__ import annotations

from pathlib import Path

import pytest

from tradingagents.storage import ledger_store
from tradingagents.storage.ledger_backfill_xml import import_xml_file


@pytest.mark.unit
def test_xml_backfill_is_archived_and_idempotent(tmp_path: Path):
    source = tmp_path / "statement.xml"
    source.write_text(
        """<FlexQueryResponse><FlexStatements><FlexStatement accountId="U1">
        <AccountInformation accountId="U1" currency="EUR"/>
        <EquitySummaryInBase>
          <EquitySummaryByReportDateInBase accountId="U1" currency="EUR"
            reportDate="20260828" cash="50" stock="50" funds="0" total="100"/>
        </EquitySummaryInBase>
        <ChangeInNAV>
          <ChangeInNAV accountId="U1" currency="EUR" fromDate="20260801"
            toDate="20260828" startingValue="90" endingValue="100"
            depositsWithdrawals="0" mtm="10" twr="11.111111"/>
        </ChangeInNAV>
        </FlexStatement></FlexStatements></FlexQueryResponse>"""
    )
    db = tmp_path / "ledger.db"
    archive = tmp_path / "archive"

    result, first = import_xml_file(
        source,
        query_id=1619916,
        db_path=db,
        xml_dir=archive,
    )
    _, second = import_xml_file(
        source,
        query_id=1619916,
        db_path=db,
        xml_dir=archive,
    )

    assert len(result.equity_summaries) == 1
    assert len(list(archive.glob("*.xml"))) == 1
    assert first is not None and first["nav_changes_upserted"] == 1
    assert second is not None
    with ledger_store.open_db(db) as conn:
        assert len(ledger_store.list_broker_equity_summaries(conn, account_id="U1")) == 1
        assert len(ledger_store.list_broker_nav_changes(conn, account_id="U1")) == 1
