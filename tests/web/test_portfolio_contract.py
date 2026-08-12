"""Contract tests for generated portfolio API types."""

from __future__ import annotations

import subprocess
from pathlib import Path

from web.backend.main import app
from web.backend.portfolio_models import PortfolioResponse

_ROOT = Path(__file__).resolve().parents[2]


def test_portfolio_openapi_uses_canonical_response_model():
    operation = app.openapi()["paths"]["/api/portfolio"]["get"]
    schema = operation["responses"]["200"]["content"]["application/json"]["schema"]

    assert schema["$ref"].endswith("/PortfolioResponse")
    assert "closed_history" in PortfolioResponse.model_json_schema()["properties"]


def test_generated_portfolio_types_are_current():
    result = subprocess.run(
        [
            str(_ROOT / ".venv" / "bin" / "python"),
            str(_ROOT / "scripts" / "generate_portfolio_ts.py"),
            "--check",
        ],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stdout + result.stderr
