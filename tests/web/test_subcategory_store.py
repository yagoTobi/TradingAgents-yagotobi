"""Tests for subcategory taxonomy schema + CRUD (cockpit-portfolio-sectors T1).

Exercises the ledger store's schema-v2 migration, seed idempotency, the
instrument_key helper, and every subcategory / instrument_subcategory helper
through a temp-file SQLite DB opened via ``open_db(path)`` (no live IBKR/yfinance).
"""

from __future__ import annotations

import sqlite3

import pytest

from tradingagents.storage.ledger_store import (
    SCHEMA_VERSION,
    create_subcategory,
    delete_subcategory,
    get_instrument_subcategories,
    get_subcategory,
    get_subcategory_by_label,
    get_unassigned_id,
    list_subcategories,
    make_instrument_key,
    open_db,
    set_instrument_subcategory,
    update_subcategory,
)


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {r["name"] for r in rows}


def test_schema_creates_tables_and_seeds_fresh_db(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        tables = _table_names(conn)
        assert "portfolio_subcategory" in tables
        assert "instrument_subcategory" in tables
        assert conn.execute("SELECT COUNT(*) FROM portfolio_subcategory").fetchone()[0] == 10
        satellites = get_subcategory_by_label(conn, "Satellites")
        gold = get_subcategory_by_label(conn, "Gold")
        assert satellites["color_hex"] == "#0891b2"
        assert gold["color_hex"] == "#ca8a04"
        assert satellites["color_hex"] != gold["color_hex"]


def test_schema_upgrade_existing_v1_db(tmp_path):
    db = tmp_path / "ledger.db"
    raw = sqlite3.connect(str(db))
    try:
        raw.executescript(
            "CREATE TABLE instruments ("
            "  con_id INTEGER PRIMARY KEY, symbol TEXT NOT NULL, asset_class TEXT NOT NULL, "
            "  description TEXT, isin TEXT, listing_exchange TEXT, multiplier REAL, "
            "  last_seen_at REAL NOT NULL"
            ");"
        )
        raw.execute(
            "INSERT INTO instruments(con_id, symbol, asset_class, last_seen_at) "
            "VALUES (1, 'VWCE', 'STK', 0.0)"
        )
        raw.execute("PRAGMA user_version = 1")
        raw.commit()
    finally:
        raw.close()

    with open_db(db) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        tables = _table_names(conn)
        assert "portfolio_subcategory" in tables
        assert "instrument_subcategory" in tables
        assert conn.execute("SELECT symbol FROM instruments WHERE con_id = 1").fetchone()["symbol"] == "VWCE"
        assert conn.execute("SELECT COUNT(*) FROM portfolio_subcategory").fetchone()[0] == 10


def test_schema_is_idempotent(tmp_path):
    db = tmp_path / "ledger.db"
    with open_db(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM portfolio_subcategory").fetchone()[0] == 10
    with open_db(db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM portfolio_subcategory").fetchone()[0] == 10


def test_v9_migration_updates_only_legacy_satellites_color(tmp_path):
    legacy_db = tmp_path / "legacy.db"
    with open_db(legacy_db) as conn:
        conn.execute(
            "UPDATE portfolio_subcategory SET color_hex = '#f59e0b' WHERE label = 'Satellites'"
        )
        conn.execute("PRAGMA user_version = 8")

    with open_db(legacy_db) as conn:
        assert get_subcategory_by_label(conn, "Satellites")["color_hex"] == "#0891b2"

    customized_db = tmp_path / "customized.db"
    with open_db(customized_db) as conn:
        conn.execute(
            "UPDATE portfolio_subcategory SET color_hex = '#123456' WHERE label = 'Satellites'"
        )
        conn.execute("PRAGMA user_version = 8")

    with open_db(customized_db) as conn:
        assert get_subcategory_by_label(conn, "Satellites")["color_hex"] == "#123456"


def test_make_instrument_key_with_isin():
    assert make_instrument_key("IE00B3RBWM25", "VWCE") == "IE00B3RBWM25"
    assert make_instrument_key("  IE00B3RBWM25  ", "VWCE") == "IE00B3RBWM25"


def test_make_instrument_key_without_isin():
    assert make_instrument_key("", "EUR.USD") == "SYM:EUR.USD"
    assert make_instrument_key(None, "CASH") == "SYM:CASH"
    assert make_instrument_key("   ", "GLD") == "SYM:GLD"


def test_list_subcategories_returns_sorted(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        rows = list_subcategories(conn)
        assert len(rows) == 10
        orders = [r["sort_order"] for r in rows]
        assert orders == sorted(orders)
        assert rows[0]["label"] == "Global Core Equity"
        assert rows[-1]["label"] == "Unassigned"


def test_create_subcategory(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        created = create_subcategory(conn, "My Custom Bucket", "#123456")
        assert created["id"] is not None
        assert created["label"] == "My Custom Bucket"
        assert created["color_hex"] == "#123456"
        assert created["is_seed"] == 0
        assert created["deletable"] == 1
        assert created["sort_order"] == 11
        assert "My Custom Bucket" in [r["label"] for r in list_subcategories(conn)]


def test_update_subcategory_label_and_color(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        updated = update_subcategory(conn, 1, label="Renamed", color_hex="#ffffff")
        assert updated["label"] == "Renamed"
        assert updated["color_hex"] == "#ffffff"
        assert get_subcategory(conn, 1)["label"] == "Renamed"
        assert get_subcategory_by_label(conn, "Renamed")["id"] == 1


def test_delete_subcategory_reassigns_holdings(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        bucket = create_subcategory(conn, "Temp", "#000000")
        key = make_instrument_key("IE00B3RBWM25", "VWCE")
        set_instrument_subcategory(conn, key, bucket["id"], "user")

        delete_subcategory(conn, bucket["id"])

        assert get_subcategory(conn, bucket["id"]) is None
        mappings = get_instrument_subcategories(conn)
        assert mappings[key]["subcategory_id"] == get_unassigned_id(conn)
        assert mappings[key]["label"] == "Unassigned"
        assert mappings[key]["source"] == "auto"


def test_delete_unassigned_raises(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn, pytest.raises(ValueError):
        delete_subcategory(conn, get_unassigned_id(conn))


def test_set_instrument_subcategory_upsert(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        key = make_instrument_key("IE00B3RBWM25", "VWCE")
        set_instrument_subcategory(conn, key, 1, "auto")
        set_instrument_subcategory(conn, key, 2, "user")

        mappings = get_instrument_subcategories(conn)
        assert mappings[key]["subcategory_id"] == 2
        assert mappings[key]["source"] == "user"
        cnt = conn.execute(
            "SELECT COUNT(*) FROM instrument_subcategory WHERE instrument_key = ?", (key,)
        ).fetchone()[0]
        assert cnt == 1


def test_get_instrument_subcategories_joins(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        k1 = make_instrument_key("IE00B3RBWM25", "VWCE")
        k2 = make_instrument_key("", "EUR.USD")
        set_instrument_subcategory(conn, k1, 1, "auto")
        set_instrument_subcategory(conn, k2, 9, "user")

        mappings = get_instrument_subcategories(conn)
        assert set(mappings.keys()) == {k1, k2}
        assert mappings[k1]["label"] == "Global Core Equity"
        assert mappings[k1]["color_hex"] == "#3b82f6"
        assert mappings[k2]["label"] == "Cash / Liquidity"
