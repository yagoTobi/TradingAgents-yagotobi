from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "skills"
    / "sven-research-refresh"
    / "scripts"
    / "source_state.py"
)
SPEC = importlib.util.spec_from_file_location("sven_source_state", SCRIPT_PATH)
assert SPEC and SPEC.loader
source_state = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(source_state)


def test_scan_deduplicates_identical_content_and_keeps_it_pending(tmp_path):
    inbox = tmp_path / "sven_research_platform" / "private" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "first.pdf").write_bytes(b"same paid source")
    (inbox / "renamed.pdf").write_bytes(b"same paid source")
    ledger = {"schemaVersion": 1, "documents": {}}

    result = source_state.scan_sources(tmp_path, inbox, ledger)

    assert result["discoveredCount"] == 1
    assert result["pendingCount"] == 1
    assert len(ledger["documents"]) == 1
    assert result["pending"][0]["status"] == "pending"


def test_complete_requires_a_known_hash_and_records_changed_files(tmp_path):
    inbox = tmp_path / "sven_research_platform" / "private" / "inbox"
    inbox.mkdir(parents=True)
    (inbox / "update.pdf").write_bytes(b"source")
    ledger = {"schemaVersion": 1, "documents": {}}
    scan = source_state.scan_sources(tmp_path, inbox, ledger)
    content_hash = scan["pending"][0]["sha256"]

    result = source_state.complete_sources(
        ledger,
        hashes=[content_hash],
        run_id="2026-08-23-refresh",
        changed_files=["news/sven_carlin/stocks/JD.json"],
    )

    assert result["completedCount"] == 1
    record = ledger["documents"][content_hash]
    assert record["status"] == "complete"
    assert record["runId"] == "2026-08-23-refresh"
    assert record["changedFiles"] == ["news/sven_carlin/stocks/JD.json"]

    with pytest.raises(ValueError, match="unknown source hashes"):
        source_state.complete_sources(
            ledger,
            hashes=["missing"],
            run_id="bad",
            changed_files=[],
        )
