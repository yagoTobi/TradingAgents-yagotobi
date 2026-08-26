#!/usr/bin/env python3
"""Generate analysis event, progress, and report TypeScript contracts."""

from __future__ import annotations

from pathlib import Path

from ts_codegen import (
    JSON_VALUE_DECLARATION,
    PydanticTypeScriptRenderer,
    parse_check_flag,
    write_or_check,
)

from web.backend.analysis_models import (
    AgentStatusEvent,
    AnalysisCompleteEvent,
    DebateUpdateEvent,
    ErrorEvent,
    MessageEvent,
    ProgressResponse,
    ProgressSnapshot,
    ReportEnvelope,
    ReportListResponse,
    ReportSummary,
    ReportUpdateEvent,
    StatsUpdateEvent,
    StreamEndEvent,
    ToolCallEvent,
)

_ROOT = Path(__file__).resolve().parent.parent
_OUT = _ROOT / "web/frontend/src/generated/analysis.ts"
_REL = "web/frontend/src/generated/analysis.ts"
_EVENTS = (
    AgentStatusEvent,
    MessageEvent,
    ToolCallEvent,
    ReportUpdateEvent,
    StatsUpdateEvent,
    DebateUpdateEvent,
    AnalysisCompleteEvent,
    ErrorEvent,
    StreamEndEvent,
)
_ROOT_MODELS = (*_EVENTS, ProgressSnapshot, ProgressResponse, ReportSummary, ReportEnvelope, ReportListResponse)
_RENDERER = PydanticTypeScriptRenderer(
    allow_json_value=True,
    contract_name="analysis",
)


def render() -> str:
    blocks = [
        "// GENERATED - DO NOT EDIT. Run: .venv/bin/python scripts/generate_analysis_ts.py",
        "",
        JSON_VALUE_DECLARATION,
        "",
    ]
    for rendered_model in _RENDERER.render_models(_ROOT_MODELS):
        blocks.extend((rendered_model, ""))
    blocks.append("export type AnalysisEvent = " + " | ".join(model.__name__ for model in _EVENTS))
    return "\n".join(blocks).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    check = parse_check_flag("Generate analysis TypeScript contracts.", argv)
    return write_or_check(
        output=_OUT,
        relative_output=_REL,
        content=render(),
        check=check,
        label="analysis contract",
        command=".venv/bin/python scripts/generate_analysis_ts.py",
    )


if __name__ == "__main__":
    raise SystemExit(main())
