#!/usr/bin/env python3
"""Generate frontend digest API types from the canonical Pydantic models."""

from __future__ import annotations

from pathlib import Path

from ts_codegen import (
    JSON_VALUE_DECLARATION,
    PydanticTypeScriptRenderer,
    parse_check_flag,
    property_name,
    write_or_check,
)

from web.backend.digest_models import (
    DigestAnalystsResponse,
    DigestDataromaResponse,
    DigestRefreshCreatedResponse,
    DigestRefreshStatusResponse,
    DigestVideoItem,
    DigestVideosResponse,
    LocalOnlyUnavailable,
    SuperinvestorOverviewResponse,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_OUT = _REPO_ROOT / "web" / "frontend" / "src" / "generated" / "digest.ts"
_OUT_REL = "web/frontend/src/generated/digest.ts"
_HEADER = "// GENERATED - DO NOT EDIT. Run: .venv/bin/python scripts/generate_digest_ts.py"
_ROOT_MODELS = (
    LocalOnlyUnavailable,
    DigestVideosResponse,
    DigestAnalystsResponse,
    DigestDataromaResponse,
    DigestRefreshCreatedResponse,
    DigestRefreshStatusResponse,
    DigestVideoItem,
    SuperinvestorOverviewResponse,
)
_RENDERER = PydanticTypeScriptRenderer(
    field_name=lambda model, name: property_name(
        model.model_fields[name].alias or name
    ),
    allow_json_value=True,
    contract_name="digest",
)


def render() -> str:
    blocks = [
        _HEADER,
        "",
        JSON_VALUE_DECLARATION,
        "",
    ]
    for rendered_model in _RENDERER.render_models(_ROOT_MODELS):
        blocks.extend((rendered_model, ""))
    return "\n".join(blocks).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    check = parse_check_flag("Generate digest TypeScript contracts.", argv)
    return write_or_check(
        output=_OUT,
        relative_output=_OUT_REL,
        content=render(),
        check=check,
        label="digest contract",
        command=".venv/bin/python scripts/generate_digest_ts.py",
    )


if __name__ == "__main__":
    raise SystemExit(main())
