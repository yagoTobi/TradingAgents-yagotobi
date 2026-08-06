"""Shared SQLite connection lifecycle for the storage stores.

The three SQLite-backed stores in this package —
:mod:`tradingagents.storage.analysis_store`,
:mod:`tradingagents.storage.ledger_store`, and
:mod:`tradingagents.storage.news_store` — all opened their connections with a
byte-identical context manager; the only per-store differences are the default
database filename and the ``_init_schema`` DDL. This module factors that
lifecycle out so all three share one implementation.

The lifecycle, unchanged from the per-store originals:

- resolve the path (caller-supplied, else the store's ``default_path_fn``),
- ``mkdir(parents=True, exist_ok=True)`` the parent directory,
- ``sqlite3.connect(..., isolation_level=None)`` — autocommit; stores drive
  their own explicit ``BEGIN``/``COMMIT`` transactions,
- ``row_factory = sqlite3.Row``,
- the three pragmas in order: ``journal_mode = WAL``, ``foreign_keys = ON``,
  ``synchronous = NORMAL``,
- the store's ``init_schema_fn`` (idempotent, create-on-first-run),
- ``yield`` the connection, and ``close()`` it in a ``finally``.

Each store keeps its own ``open_db`` (same signature), ``_default_db_path`` and
``_init_schema`` — only the connection plumbing lives here.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path


@contextmanager
def open_sqlite(
    path: Path | None,
    default_path_fn: Callable[[], Path],
    init_schema_fn: Callable[[sqlite3.Connection], None],
) -> Iterator[sqlite3.Connection]:
    """Open a store connection with the shared pragmas; init schema on first use.

    ``path`` is the caller-supplied database path (``None`` -> ``default_path_fn()``).
    ``init_schema_fn`` receives the open connection and must be idempotent.
    """
    path = path or default_path_fn()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), isolation_level=None)  # autocommit; explicit txns
    try:
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode = WAL")
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA synchronous = NORMAL")
        init_schema_fn(conn)
        yield conn
    finally:
        conn.close()
