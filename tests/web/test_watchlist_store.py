"""Tests for the watchlist schema + store CRUD (cockpit T28).

Exercises the schema-v3 migration (fresh + upgrade + idempotent), the
non-null-Unassigned-sentinel dedup key, every store helper, and the DB-level
CHECK backstops — all through a temp-file SQLite DB opened via ``open_db(path)``
(no live IBKR/yfinance, no network).
"""

from __future__ import annotations

import sqlite3

import pytest

from tradingagents.storage.ledger_store import (
    MAX_THESIS_NOTE_LEN,
    SCHEMA_VERSION,
    create_subcategory,
    create_watchlist_entry,
    delete_subcategory,
    delete_watchlist_entry,
    get_unassigned_id,
    get_watchlist_entry,
    list_watchlist,
    make_instrument_key,
    open_db,
    update_watchlist_entry,
)


def _table_names(conn: sqlite3.Connection) -> set[str]:
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {r["name"] for r in rows}


def _columns(conn: sqlite3.Connection, table: str) -> dict[str, dict]:
    return {r["name"]: dict(r) for r in conn.execute(f"PRAGMA table_info({table})").fetchall()}


def test_schema_creates_watchlist_table_fresh_db(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        assert "watchlist" in _table_names(conn)
        cols = _columns(conn, "watchlist")
        assert set(cols) == {
            "watchlist_id", "instrument_key", "symbol", "isin", "subcategory_id",
            "thesis_note", "trigger_price", "trigger_direction",
            "created_at", "updated_at", "archived_at",
        }
        assert cols["subcategory_id"]["notnull"] == 1
        assert cols["instrument_key"]["notnull"] == 1
        assert cols["symbol"]["notnull"] == 1
        assert cols["isin"]["notnull"] == 0
        assert cols["archived_at"]["notnull"] == 0


def test_schema_watchlist_unique_index_on_instrument_and_subcat(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        idx = conn.execute("PRAGMA index_list(watchlist)").fetchall()
        unique_cols = []
        for row in idx:
            if row["unique"]:
                cols = [c["name"] for c in conn.execute(f"PRAGMA index_info({row['name']})").fetchall()]
                unique_cols.append(cols)
        assert ["instrument_key", "subcategory_id"] in unique_cols


def test_schema_is_idempotent(tmp_path):
    db = tmp_path / "ledger.db"
    with open_db(db) as conn:
        assert "watchlist" in _table_names(conn)
    with open_db(db) as conn:
        assert "watchlist" in _table_names(conn)
        assert conn.execute("SELECT COUNT(*) FROM watchlist").fetchone()[0] == 0


def test_schema_upgrade_adds_watchlist_to_pre_watchlist_db(tmp_path):
    db = tmp_path / "ledger.db"
    raw = sqlite3.connect(str(db))
    try:
        raw.executescript(
            "CREATE TABLE portfolio_subcategory ("
            "  id INTEGER PRIMARY KEY, label TEXT NOT NULL UNIQUE, color_hex TEXT NOT NULL, "
            "  sort_order INTEGER NOT NULL, is_seed INTEGER NOT NULL DEFAULT 0, deletable INTEGER NOT NULL DEFAULT 1"
            ");"
        )
        raw.execute(
            "INSERT INTO portfolio_subcategory(id, label, color_hex, sort_order, is_seed, deletable) "
            "VALUES (99, 'Legacy Bucket', '#000000', 99, 0, 1)"
        )
        raw.execute("PRAGMA user_version = 2")
        raw.commit()
    finally:
        raw.close()

    with open_db(db) as conn:
        assert conn.execute("PRAGMA user_version").fetchone()[0] == SCHEMA_VERSION
        assert "watchlist" in _table_names(conn)
        assert conn.execute(
            "SELECT label FROM portfolio_subcategory WHERE id = 99"
        ).fetchone()["label"] == "Legacy Bucket"
        entry = create_watchlist_entry(
            conn, instrument_key="IE00B3RBWM25", symbol="VWCE", subcategory_id=99, thesis_note="legacy"
        )
        assert entry["subcategory_id"] == 99


def test_create_and_get_round_trip(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        entry = create_watchlist_entry(
            conn,
            instrument_key="IE00B3RBWM25",
            symbol="VWCE",
            isin="IE00B3RBWM25",
            subcategory_id=1,
            thesis_note="core global equity candidate",
            trigger_price=105.5,
            trigger_direction="above",
        )
        assert entry["watchlist_id"] is not None
        assert entry["symbol"] == "VWCE"
        assert entry["subcategory_id"] == 1
        assert entry["trigger_price"] == 105.5
        assert entry["trigger_direction"] == "above"
        assert entry["archived_at"] is None
        assert entry["created_at"] == entry["updated_at"]

        fetched = get_watchlist_entry(conn, entry["watchlist_id"])
        assert fetched == entry


def test_create_defaults_to_real_unassigned_bucket(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        entry = create_watchlist_entry(
            conn, instrument_key="SYM:GLD", symbol="GLD", thesis_note="gold watch"
        )
        assert entry["subcategory_id"] == get_unassigned_id(conn)
        assert entry["subcategory_id"] is not None


def test_duplicate_same_instrument_same_bucket_raises(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        create_watchlist_entry(conn, instrument_key="IE00B3RBWM25", symbol="VWCE", subcategory_id=1, thesis_note="a")
        with pytest.raises(sqlite3.IntegrityError):
            create_watchlist_entry(conn, instrument_key="IE00B3RBWM25", symbol="VWCE", subcategory_id=1, thesis_note="b")


def test_same_instrument_different_bucket_allowed(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        a = create_watchlist_entry(conn, instrument_key="IE00B3RBWM25", symbol="VWCE", subcategory_id=1, thesis_note="core")
        b = create_watchlist_entry(conn, instrument_key="IE00B3RBWM25", symbol="VWCE", subcategory_id=4, thesis_note="satellite")
        assert a["watchlist_id"] != b["watchlist_id"]
        assert {r["subcategory_id"] for r in list_watchlist(conn)} == {1, 4}


def test_default_unassigned_dedups_when_omitted_twice(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        create_watchlist_entry(conn, instrument_key="SYM:GLD", symbol="GLD", thesis_note="first")
        with pytest.raises(sqlite3.IntegrityError):
            create_watchlist_entry(conn, instrument_key="SYM:GLD", symbol="GLD", thesis_note="second")


def test_list_orders_newest_first_and_filters(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        first = create_watchlist_entry(conn, instrument_key="SYM:A", symbol="A", subcategory_id=1, thesis_note="a")
        second = create_watchlist_entry(conn, instrument_key="SYM:B", symbol="B", subcategory_id=4, thesis_note="b")
        rows = list_watchlist(conn)
        assert [r["watchlist_id"] for r in rows] == [second["watchlist_id"], first["watchlist_id"]]
        assert [r["symbol"] for r in list_watchlist(conn, subcategory_id=4)] == ["B"]


def test_update_partial_fields_only(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        entry = create_watchlist_entry(
            conn, instrument_key="SYM:A", symbol="A", subcategory_id=1,
            thesis_note="original", trigger_price=10.0, trigger_direction="above",
        )
        updated = update_watchlist_entry(conn, entry["watchlist_id"], thesis_note="revised")
        assert updated["thesis_note"] == "revised"
        assert updated["trigger_price"] == 10.0
        assert updated["trigger_direction"] == "above"
        assert updated["subcategory_id"] == 1
        assert updated["updated_at"] >= entry["updated_at"]


def test_update_clears_nullable_with_explicit_none(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        entry = create_watchlist_entry(
            conn, instrument_key="SYM:A", symbol="A", thesis_note="t",
            trigger_price=10.0, trigger_direction="above",
        )
        updated = update_watchlist_entry(
            conn, entry["watchlist_id"], trigger_price=None, trigger_direction=None
        )
        assert updated["trigger_price"] is None
        assert updated["trigger_direction"] is None


def test_update_no_fields_is_noop(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        entry = create_watchlist_entry(conn, instrument_key="SYM:A", symbol="A", thesis_note="t")
        same = update_watchlist_entry(conn, entry["watchlist_id"])
        assert same == entry


def test_update_move_bucket_collision_raises(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        create_watchlist_entry(conn, instrument_key="SYM:A", symbol="A", subcategory_id=1, thesis_note="in-1")
        mover = create_watchlist_entry(conn, instrument_key="SYM:A", symbol="A", subcategory_id=4, thesis_note="in-4")
        with pytest.raises(sqlite3.IntegrityError):
            update_watchlist_entry(conn, mover["watchlist_id"], subcategory_id=1)


def test_archive_hides_from_default_list(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        entry = create_watchlist_entry(conn, instrument_key="SYM:A", symbol="A", thesis_note="t")
        update_watchlist_entry(conn, entry["watchlist_id"], archived_at=123.0)
        assert list_watchlist(conn) == []
        assert len(list_watchlist(conn, include_archived=True)) == 1


def test_delete_returns_true_then_false(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        entry = create_watchlist_entry(conn, instrument_key="SYM:A", symbol="A", thesis_note="t")
        assert delete_watchlist_entry(conn, entry["watchlist_id"]) is True
        assert delete_watchlist_entry(conn, entry["watchlist_id"]) is False
        assert get_watchlist_entry(conn, entry["watchlist_id"]) is None


def test_check_rejects_invalid_trigger_direction(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn, pytest.raises(sqlite3.IntegrityError):
        create_watchlist_entry(
            conn, instrument_key="SYM:A", symbol="A", thesis_note="t", trigger_direction="sideways"
        )


def test_check_rejects_oversized_thesis_note(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn, pytest.raises(sqlite3.IntegrityError):
        create_watchlist_entry(
            conn, instrument_key="SYM:A", symbol="A", thesis_note="x" * (MAX_THESIS_NOTE_LEN + 1)
        )


def test_bad_subcategory_fk_rejected(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn, pytest.raises(sqlite3.IntegrityError):
        create_watchlist_entry(
            conn, instrument_key="SYM:A", symbol="A", subcategory_id=9999, thesis_note="t"
        )


def test_bucket_delete_cascades_watchlist_rows(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        bucket = create_subcategory(conn, "Temp", "#000000")
        entry = create_watchlist_entry(
            conn, instrument_key="SYM:A", symbol="A", subcategory_id=bucket["id"], thesis_note="t"
        )
        delete_subcategory(conn, bucket["id"])
        assert get_watchlist_entry(conn, entry["watchlist_id"]) is None


def test_instrument_key_helper_matches_store(tmp_path):
    with open_db(tmp_path / "ledger.db") as conn:
        key = make_instrument_key("IE00B3RBWM25", "VWCE")
        entry = create_watchlist_entry(conn, instrument_key=key, symbol="VWCE", isin="IE00B3RBWM25", thesis_note="t")
        assert entry["instrument_key"] == "IE00B3RBWM25"
