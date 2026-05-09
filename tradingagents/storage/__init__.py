"""Storage layer: SQLite-backed index over filesystem-canonical analysis runs.

Public surface is :mod:`tradingagents.storage.analysis_store`. CLI tools live
under :mod:`tradingagents.storage.backfill` and :mod:`tradingagents.storage.evaluate`.
"""

from tradingagents.storage.analysis_store import (
    AnalysisStore,
    open_db,
    make_run_id,
)

__all__ = ["AnalysisStore", "open_db", "make_run_id"]
