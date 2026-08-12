from pathlib import Path

from tradingagents.storage.artifacts import run_artifact_paths


def test_run_artifact_paths_are_isolated_by_run_id(tmp_path: Path):
    first = run_artifact_paths(
        tmp_path, ticker="AAPL", trade_date="2026-01-15", run_id="run-1"
    )
    second = run_artifact_paths(
        tmp_path, ticker="AAPL", trade_date="2026-01-15", run_id="run-2"
    )

    assert first.state_log != second.state_log
    assert first.reports != second.reports
    assert first.state_log == (
        tmp_path / "AAPL" / "2026-01-15" / "runs" / "run-1" / "state.json"
    )
