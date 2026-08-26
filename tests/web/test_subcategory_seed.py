"""Tests for the hybrid auto-seed classifier (cockpit-portfolio-sectors T2).

Exercises the deterministic ``_auto_classify`` rules and the override-safe
``seed_auto_subcategories`` UPSERT through a temp-file SQLite DB opened via
``open_db(path)`` (no live IBKR/yfinance).
"""

from __future__ import annotations

import time

import pytest

from tradingagents.storage import ledger_store
from web.backend.portfolio import _auto_classify, seed_auto_subcategories


@pytest.fixture
def db(tmp_path):
    with ledger_store.open_db(tmp_path / "test.db") as conn:
        yield conn


def _insert_instrument(conn, symbol, description, isin="", asset_class="STK"):
    conn.execute(
        "INSERT OR IGNORE INTO instruments(con_id, symbol, description, isin, asset_class, last_seen_at) "
        "VALUES (abs(random()), ?, ?, ?, ?, ?)",
        (symbol, description, isin, asset_class, time.time()),
    )


def _get_label(conn, instrument_key):
    row = conn.execute(
        "SELECT s.label FROM instrument_subcategory i "
        "JOIN portfolio_subcategory s ON s.id = i.subcategory_id "
        "WHERE i.instrument_key = ?",
        (instrument_key,),
    ).fetchone()
    return row["label"] if row else None


class TestAutoClassify:
    def test_gold(self):
        assert _auto_classify("XETRA-GOLD", "4GLD", "STK") == "Gold"

    def test_crypto_bitcoin(self):
        assert _auto_classify("COINSHARES BITCOIN ETP", "BITC", "STK") == "Crypto"

    def test_fixed_income_hy(self):
        assert _auto_classify("ISHARES EURO HY CORP BOND", "IHYG", "STK") == "Fixed Income"

    def test_satellite_hydrogen(self):
        assert _auto_classify("AMUNDI GLOBAL HYDROGEN ESG", "ANRJ", "STK") == "Satellites"

    def test_satellite_rare_earth_symbol_without_metadata(self):
        assert _auto_classify("REMX", "REMX", "STK") == "Satellites"

    def test_european_equity_stoxx(self):
        assert _auto_classify("XTRACKERS EURO STOXX 50", "XESC", "STK") == "European Equity"

    def test_european_equity_dax(self):
        assert _auto_classify("AMUNDI CR DAX UCITS ETF DIST", "CBDAX", "STK") == "European Equity"

    def test_global_core_equity_world(self):
        assert _auto_classify("VANGUARD FTSE ALL-WORLD", "VWCE", "STK") == "Global Core Equity"

    def test_global_core_equity_msci_world(self):
        assert _auto_classify("ISHARES MSCI WORLD", "IWRD", "STK") == "Global Core Equity"

    def test_low_vol(self):
        assert _auto_classify("MSCI WORLD MIN VOL ETF", "MVOL", "STK") == "Low Volatility / Quality"

    def test_quality(self):
        assert _auto_classify("ISHARES QUALITY FACTOR", "QUAL", "STK") == "Low Volatility / Quality"

    def test_forex_pair(self):
        assert _auto_classify("EUR/USD", "EUR.USD", "STK") == "Cash / Liquidity"

    def test_cash_asset_class(self):
        assert _auto_classify("", "USD", "CASH") == "Cash / Liquidity"

    def test_unknown_lands_in_unassigned(self):
        assert _auto_classify("SOME RANDOM HOLDING XYZ", "XYZ", "STK") == "Unassigned"

    @pytest.mark.parametrize(
        ("description", "symbol", "isin", "expected"),
        [
            ("ALPHABET INC-CL A", "GOOGL", "US02079K3059", "Global Core Equity"),
            ("INDUSTRIA DE DISENO TEXTIL", "ITX", "ES0148396007", "European Equity"),
            ("ISHAR GL CL EN TR UCI ETF-US", "INRG", "IE00B1XNHC34", "Satellites"),
            ("ISH CR BIR HGD ES UETF-EI", "IRCP", "IE00B6X2VY59", "Fixed Income"),
            ("SS SPDR S&P GLOBAL DIVIDEND", "GLDV", "IE00B9CQXS71", "Low Volatility / Quality"),
        ],
    )
    def test_stable_isin_overrides_place_truncated_holdings(
        self,
        description,
        symbol,
        isin,
        expected,
    ):
        assert _auto_classify(description, symbol, "STK", isin) == expected


class TestSeedAutoSubcategories:
    def test_seeds_from_instruments_table(self, db):
        _insert_instrument(db, "4GLD", "XETRA-GOLD", isin="DE000A0S9GB0")
        _insert_instrument(db, "BITC", "COINSHARES BITCOIN ETP", isin="GB00BLD4ZL17")
        count = seed_auto_subcategories(db)
        assert count == 2
        assert _get_label(db, "DE000A0S9GB0") == "Gold"
        assert _get_label(db, "GB00BLD4ZL17") == "Crypto"

    def test_no_isin_uses_sym_key(self, db):
        _insert_instrument(db, "EUR.USD", "EUR/USD", isin="")
        seed_auto_subcategories(db)
        assert _get_label(db, "SYM:EUR.USD") == "Cash / Liquidity"

    def test_override_not_clobbered(self, db):
        _insert_instrument(db, "VWCE", "VANGUARD FTSE ALL-WORLD", isin="IE00B3RBWM25")
        seed_auto_subcategories(db)
        assert _get_label(db, "IE00B3RBWM25") == "Global Core Equity"

        satellites_id = next(
            b["id"] for b in ledger_store.list_subcategories(db) if b["label"] == "Satellites"
        )
        ledger_store.set_instrument_subcategory(db, "IE00B3RBWM25", satellites_id, "user")

        seed_auto_subcategories(db)
        assert _get_label(db, "IE00B3RBWM25") == "Satellites"

    def test_idempotent(self, db):
        _insert_instrument(db, "4GLD", "XETRA-GOLD", isin="DE000A0S9GB0")
        seed_auto_subcategories(db)
        seed_auto_subcategories(db)
        rows = db.execute(
            "SELECT COUNT(*) n FROM instrument_subcategory WHERE instrument_key='DE000A0S9GB0'"
        ).fetchone()["n"]
        assert rows == 1

    def test_existing_auto_unassigned_is_reclassified(self, db):
        _insert_instrument(
            db,
            "GOOGL",
            "ALPHABET INC-CL A",
            isin="US02079K3059",
        )
        unassigned_id = ledger_store.get_unassigned_id(db)
        ledger_store.set_instrument_subcategory(
            db,
            "US02079K3059",
            unassigned_id,
            "auto",
        )

        seed_auto_subcategories(db)

        assert _get_label(db, "US02079K3059") == "Global Core Equity"
