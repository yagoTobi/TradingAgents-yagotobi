"""Unit tests for tradingagents/cycle/show.py — Typer CLI smoke tests.

Wave 0: stubs (this file). Wave 2 implementation (Task 3) fills bodies.
Uses typer.testing.CliRunner — first project test to do so (PATTERNS.md
"No Analog Found" — but CliRunner is a transitive dep via typer 0.25.1).
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner


runner = CliRunner()


@pytest.fixture()
def db_path(tmp_path: Path) -> Path:
    return tmp_path / "ledger.db"


@pytest.mark.unit
def test_show_renders_summary(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 2 Task 3 implements")


@pytest.mark.unit
def test_exit_code_unreconciled(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 2 Task 3 implements")


@pytest.mark.unit
def test_explicit_date_no_walkback(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 2 Task 3 implements")


@pytest.mark.unit
def test_json_output_schema(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 2 Task 3 implements")


@pytest.mark.unit
def test_exit_2_on_missing_db(tmp_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 2 Task 3 implements")


@pytest.mark.unit
def test_invalid_date_format_exits_2(db_path, monkeypatch):
    pytest.fail("Wave 0 stub — Wave 2 Task 3 implements")
