"""Unit tests for ``map_analyst_ticker`` (cockpit-m2 T3).

Covers the IBKR ``listing_exchange`` -> yfinance suffix table: EU suffixing,
US no-suffix, case-insensitive lookup, and the unverified flag for unknown or
missing exchange codes.
"""

from __future__ import annotations

from web.backend.portfolio import map_analyst_ticker


def test_xetra_adds_de():
    ticker, unverified = map_analyst_ticker("VWCE", "XETRA")
    assert ticker == "VWCE.DE"
    assert unverified is False


def test_ibis_adds_de():
    ticker, unverified = map_analyst_ticker("SAP", "IBIS")
    assert ticker == "SAP.DE"
    assert unverified is False


def test_lse_adds_l():
    ticker, unverified = map_analyst_ticker("BP", "LSE")
    assert ticker == "BP.L"
    assert unverified is False


def test_lseetf_adds_l():
    ticker, unverified = map_analyst_ticker("CSPX", "LSEETF")
    assert ticker == "CSPX.L"
    assert unverified is False


def test_aeb_adds_as():
    ticker, unverified = map_analyst_ticker("RDSA", "AEB")
    assert ticker == "RDSA.AS"
    assert unverified is False


def test_sbf_adds_pa():
    ticker, unverified = map_analyst_ticker("AIR", "SBF")
    assert ticker == "AIR.PA"
    assert unverified is False


def test_bvme_adds_mi():
    ticker, unverified = map_analyst_ticker("ENI", "BVME")
    assert ticker == "ENI.MI"
    assert unverified is False


def test_ebs_adds_sw():
    ticker, unverified = map_analyst_ticker("NESN", "EBS")
    assert ticker == "NESN.SW"
    assert unverified is False


def test_nasdaq_no_suffix():
    ticker, unverified = map_analyst_ticker("AAPL", "NASDAQ")
    assert ticker == "AAPL"
    assert unverified is False


def test_nyse_no_suffix():
    ticker, unverified = map_analyst_ticker("JPM", "NYSE")
    assert ticker == "JPM"
    assert unverified is False


def test_unknown_exchange_flagged():
    ticker, unverified = map_analyst_ticker("XYZ", "UNKN")
    assert ticker == "XYZ"
    assert unverified is True


def test_none_exchange_flagged():
    ticker, unverified = map_analyst_ticker("XYZ", None)
    assert ticker == "XYZ"
    assert unverified is True


def test_case_insensitive_lookup():
    ticker, unverified = map_analyst_ticker("VWCE", "xetra")
    assert ticker == "VWCE.DE"
    assert unverified is False
