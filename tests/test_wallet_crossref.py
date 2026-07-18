"""Unit tests for the stance-aware, in-process wallet cross-reference (cockpit M3 T6).

The portfolio provider is INJECTED (a plain callable returning a payload dict) so
these tests never touch HTTP, IBKR, or the ledger DB — only the cross-ref logic
and its persistence into ``report_tickers`` via ``news_store``.

Mirrors ``tests/test_news_store.py`` style: ``@pytest.mark.unit`` (module-level),
``tmp_path`` db, explicit path passed to ``open_db``.
"""

from __future__ import annotations

import datetime
import time
from pathlib import Path

import pytest

from tradingagents.dataflows import wallet_crossref
from tradingagents.storage import news_store

pytestmark = pytest.mark.unit


# ---------- fixtures / helpers ----------


@pytest.fixture()
def conn(tmp_path: Path):
    db_path = tmp_path / "news.db"
    with news_store.open_db(db_path) as c:
        yield c


def _seed_video(conn, video_id: str = "vid1", channel_id: str = "chan1") -> None:
    # report_tickers.video_id has a FK to videos(video_id) with foreign_keys=ON,
    # so the video row must exist before we can seed per-ticker rows.
    news_store.upsert_video(
        conn,
        video_id=video_id,
        channel_id=channel_id,
        title=f"Video {video_id}",
        transcript_status="ok",
    )


def _seed_ticker(
    conn,
    video_id: str,
    ticker: str,
    *,
    stance: str | None = None,
    ticker_unverified: bool = False,
) -> None:
    news_store.upsert_report_ticker(
        conn,
        video_id=video_id,
        ticker=ticker,
        ticker_unverified=ticker_unverified,
        stance=stance,
    )


def _row(conn, video_id: str, ticker: str) -> dict:
    for r in news_store.list_report_tickers(conn, video_id):
        if r["ticker"] == ticker:
            return r
    raise AssertionError(f"report ticker {ticker!r} not found for {video_id!r}")


def _payload(positions: list[dict], **extra) -> dict:
    p = {
        "reconciled": True,
        "positions": positions,
        "nav_eur": 1000.0,
        "account_id": "U1234567",
    }
    p.update(extra)
    return p


def _provider(positions: list[dict], **extra):
    """Build an injected provider callable returning a canned payload."""
    return lambda: _payload(positions, **extra)


# ---------- held / non-held (stance preserved) ----------


def test_held_ticker_sets_held_matched_symbol_and_preserves_stance(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL", stance="bearish")
    provider = _provider(
        [{"symbol": "AAPL", "analyst_ticker": "AAPL", "listing_exchange": "NASDAQ"}]
    )

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", "AAPL")
    assert row["held"] == 1
    assert row["matched_symbol"] == "AAPL"
    assert row["cross_ref_status"] == "ok"
    # "you hold X; creator bearish X" must remain expressible — stance untouched.
    assert row["stance"] == "bearish"


def test_non_held_ticker_is_false_with_null_matched_symbol(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "TSLA", stance="bullish")
    provider = _provider(
        [{"symbol": "AAPL", "analyst_ticker": "AAPL", "listing_exchange": "NASDAQ"}]
    )

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", "TSLA")
    assert row["held"] == 0
    assert row["matched_symbol"] is None
    assert row["cross_ref_status"] == "ok"
    assert row["stance"] == "bullish"


# ---------- empty / unavailable / timeout ----------


def test_empty_but_readable_portfolio_is_ok_and_not_held(conn):
    # Genuine empty (readable, no error) => 'ok' + held=false (documented rule).
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL")
    provider = _provider([], reconciled=False)

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", "AAPL")
    assert row["held"] == 0
    assert row["matched_symbol"] is None
    assert row["cross_ref_status"] == "ok"


def test_provider_raises_is_unavailable_and_does_not_crash(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL", stance="bullish")

    def boom():
        raise RuntimeError("IBKR ledger unreadable")

    # Must NOT propagate the exception.
    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=boom)

    row = _row(conn, "vid1", "AAPL")
    assert row["cross_ref_status"] == "unavailable"
    assert row["held"] == 0
    assert row["matched_symbol"] is None
    # stance still preserved even on the unavailable path.
    assert row["stance"] == "bullish"


def test_provider_error_key_is_unavailable_even_with_positions(conn):
    # A payload flagged with a truthy `error` is treated as unreadable, so a
    # position present in it must NOT produce held=true.
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL")
    provider = _provider(
        [{"symbol": "AAPL", "analyst_ticker": "AAPL"}],
        reconciled=False,
        error="ledger locked",
    )

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", "AAPL")
    assert row["cross_ref_status"] == "unavailable"
    assert row["held"] == 0
    assert row["matched_symbol"] is None


def test_slow_provider_is_bounded_by_timeout_to_unavailable(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL")

    def slow():
        time.sleep(0.5)
        return _payload([{"symbol": "AAPL", "analyst_ticker": "AAPL"}])

    wallet_crossref.cross_reference_report_tickers(
        conn, "vid1", portfolio_provider=slow, timeout_s=0.05
    )

    row = _row(conn, "vid1", "AAPL")
    assert row["cross_ref_status"] == "unavailable"
    assert row["held"] == 0


# ---------- normalization (pinned rules, shared with M2 _EXCHANGE_SUFFIX) ----------


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("AAPL", "AAPL"),
        ("aapl", "AAPL"),
        ("$AAPL", "AAPL"),
        ("  msft ", "MSFT"),
        ("BRK.B", "BRKB"),
        ("BRK-B", "BRKB"),
        ("BRK B", "BRKB"),
        ("SAP.DE", "SAP"),   # exchange suffix stripped
        ("ASML.AS", "ASML"),
        ("VOD.L", "VOD"),
        ("", ""),
        (None, ""),
    ],
)
def test_normalize_symbol_rules(raw, expected):
    assert wallet_crossref.normalize_symbol(raw) == expected


@pytest.mark.parametrize(
    "report_ticker, holding, should_match, expected_matched",
    [
        # dot vs dash vs space share-class forms all collapse.
        ("BRK.B", {"symbol": "BRK B", "analyst_ticker": "BRK-B", "listing_exchange": "NYSE"}, True, "BRK-B"),
        ("BRK-B", {"symbol": "BRK B", "analyst_ticker": "BRK-B", "listing_exchange": "NYSE"}, True, "BRK-B"),
        # exchange suffix: holding SAP.DE, creator says bare SAP -> match.
        ("SAP", {"symbol": "SAP", "analyst_ticker": "SAP.DE", "listing_exchange": "XETRA"}, True, "SAP.DE"),
        # $-prefixed cashtag.
        ("$AAPL", {"symbol": "AAPL", "analyst_ticker": "AAPL", "listing_exchange": "NASDAQ"}, True, "AAPL"),
        # genuine non-match.
        ("SAP", {"symbol": "ASML", "analyst_ticker": "ASML.AS", "listing_exchange": "AEB"}, False, None),
    ],
)
def test_normalization_matching(conn, report_ticker, holding, should_match, expected_matched):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", report_ticker)
    provider = _provider([holding])

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", report_ticker)
    assert row["cross_ref_status"] == "ok"
    if should_match:
        assert row["held"] == 1
        assert row["matched_symbol"] == expected_matched
    else:
        assert row["held"] == 0
        assert row["matched_symbol"] is None


def test_holding_without_analyst_ticker_derives_via_m2_helper(conn):
    # Holding carries only symbol + listing_exchange; analyst_ticker is derived
    # with map_analyst_ticker (SAP + XETRA -> SAP.DE), reusing the M2 mapping.
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "SAP")
    provider = _provider([{"symbol": "SAP", "listing_exchange": "XETRA"}])

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", "SAP")
    assert row["held"] == 1
    assert row["matched_symbol"] == "SAP.DE"
    assert row["cross_ref_status"] == "ok"


# ---------- ticker_unverified handling ----------


def test_unverified_ticker_still_matches_and_flag_is_preserved(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL", stance="bullish", ticker_unverified=True)
    provider = _provider([{"symbol": "AAPL", "analyst_ticker": "AAPL"}])

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", "AAPL")
    assert row["held"] == 1
    assert row["matched_symbol"] == "AAPL"
    # cross-ref must NOT clear the verify-ticker caveat.
    assert row["ticker_unverified"] == 1


def test_unverified_non_held_ticker_flag_preserved(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "XYZ", ticker_unverified=True)
    provider = _provider([{"symbol": "AAPL", "analyst_ticker": "AAPL"}])

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", "XYZ")
    assert row["held"] == 0
    assert row["matched_symbol"] is None
    assert row["ticker_unverified"] == 1


# ---------- stale ----------


def test_stale_flag_marks_status_stale_but_still_matches(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL", stance="bullish")
    provider = _provider([{"symbol": "AAPL", "analyst_ticker": "AAPL"}], stale=True)

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)

    row = _row(conn, "vid1", "AAPL")
    assert row["cross_ref_status"] == "stale"
    # readable-but-stale holdings still produce a match, just flagged.
    assert row["held"] == 1
    assert row["matched_symbol"] == "AAPL"
    assert row["stance"] == "bullish"


def test_stale_by_age_threshold(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL")
    provider = _provider(
        [{"symbol": "AAPL", "analyst_ticker": "AAPL"}], as_of_date="2025-01-01"
    )

    wallet_crossref.cross_reference_report_tickers(
        conn,
        "vid1",
        portfolio_provider=provider,
        now=datetime.date(2025, 2, 1),
        stale_after_days=4,
    )

    row = _row(conn, "vid1", "AAPL")
    assert row["cross_ref_status"] == "stale"
    assert row["held"] == 1


def test_fresh_as_of_date_is_ok(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL")
    provider = _provider(
        [{"symbol": "AAPL", "analyst_ticker": "AAPL"}], as_of_date="2025-01-30"
    )

    wallet_crossref.cross_reference_report_tickers(
        conn,
        "vid1",
        portfolio_provider=provider,
        now=datetime.date(2025, 2, 1),
        stale_after_days=4,
    )

    row = _row(conn, "vid1", "AAPL")
    assert row["cross_ref_status"] == "ok"
    assert row["held"] == 1


# ---------- re-run semantics (cross-ref only, idempotent) ----------


def test_rerun_same_holdings_is_idempotent(conn):
    _seed_video(conn)
    _seed_ticker(conn, "vid1", "AAPL", stance="bearish")
    _seed_ticker(conn, "vid1", "TSLA", stance="bullish")
    provider = _provider(
        [{"symbol": "AAPL", "analyst_ticker": "AAPL", "listing_exchange": "NASDAQ"}]
    )

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)
    first = {r["ticker"]: dict(r) for r in news_store.list_report_tickers(conn, "vid1")}

    wallet_crossref.cross_reference_report_tickers(conn, "vid1", portfolio_provider=provider)
    second = {r["ticker"]: dict(r) for r in news_store.list_report_tickers(conn, "vid1")}

    assert first == second  # identical rows incl. id, held, matched_symbol, status, stance
    assert first["AAPL"]["held"] == 1 and first["AAPL"]["stance"] == "bearish"
    assert first["TSLA"]["held"] == 0


def test_rerun_cross_reference_reflects_holdings_change_across_videos(conn):
    _seed_video(conn, "vidA")
    _seed_video(conn, "vidB")
    _seed_ticker(conn, "vidA", "AAPL", stance="bullish")
    _seed_ticker(conn, "vidB", "TSLA", stance="bearish")

    # First holdings snapshot: hold AAPL only.
    hold_aapl = _provider([{"symbol": "AAPL", "analyst_ticker": "AAPL"}])
    wallet_crossref.rerun_cross_reference(
        conn, video_ids=["vidA", "vidB"], portfolio_provider=hold_aapl
    )
    assert _row(conn, "vidA", "AAPL")["held"] == 1
    assert _row(conn, "vidB", "TSLA")["held"] == 0

    # Holdings change: now hold TSLA only -> re-run cross-ref ONLY.
    hold_tsla = _provider([{"symbol": "TSLA", "analyst_ticker": "TSLA"}])
    wallet_crossref.rerun_cross_reference(
        conn, video_ids=["vidA", "vidB"], portfolio_provider=hold_tsla
    )
    assert _row(conn, "vidA", "AAPL")["held"] == 0
    assert _row(conn, "vidB", "TSLA")["held"] == 1

    # stance must survive a re-run (cross-ref must not re-summarize / clobber stance).
    assert _row(conn, "vidA", "AAPL")["stance"] == "bullish"
    assert _row(conn, "vidB", "TSLA")["stance"] == "bearish"


def test_rerun_all_videos_when_video_ids_omitted(conn):
    _seed_video(conn, "vidA")
    _seed_ticker(conn, "vidA", "AAPL")
    provider = _provider([{"symbol": "AAPL", "analyst_ticker": "AAPL"}])

    result = wallet_crossref.rerun_cross_reference(conn, portfolio_provider=provider)

    assert "vidA" in result
    assert _row(conn, "vidA", "AAPL")["held"] == 1


def test_rerun_unavailable_marks_all_rows_unavailable(conn):
    _seed_video(conn, "vidA")
    _seed_ticker(conn, "vidA", "AAPL")
    _seed_ticker(conn, "vidA", "TSLA")

    def boom():
        raise TimeoutError("holdings read timed out")

    wallet_crossref.rerun_cross_reference(
        conn, video_ids=["vidA"], portfolio_provider=boom
    )

    for tkr in ("AAPL", "TSLA"):
        row = _row(conn, "vidA", tkr)
        assert row["cross_ref_status"] == "unavailable"
        assert row["held"] == 0
