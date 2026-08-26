#!/usr/bin/env python3
"""Generate frontend portfolio API types from the canonical Pydantic models.

Usage::

    .venv/bin/python scripts/generate_portfolio_ts.py
    .venv/bin/python scripts/generate_portfolio_ts.py --check

The generator intentionally supports the small, explicit annotation vocabulary
used by ``web.backend.portfolio_models``. Adding an unsupported annotation fails
loudly instead of silently emitting an unsafe TypeScript type.
"""

from __future__ import annotations

from pathlib import Path

from ts_codegen import (
    PydanticTypeScriptRenderer,
    parse_check_flag,
    property_name,
    write_or_check,
)

from web.backend.portfolio_models import (
    ClosedPositionsResponse,
    PortfolioResponse,
    PortfolioReturnsBatchRequest,
    PortfolioReturnsBatchResponse,
    PortfolioSubcategoriesResponse,
    PriceReturns,
)

_REPO_ROOT = Path(__file__).resolve().parent.parent
_OUT = _REPO_ROOT / "web" / "frontend" / "src" / "generated" / "portfolio.ts"
_OUT_REL = "web/frontend/src/generated/portfolio.ts"
_HEADER = (
    "// GENERATED - DO NOT EDIT. "
    "Run: .venv/bin/python scripts/generate_portfolio_ts.py"
)
_ROOT_MODELS = (
    PortfolioResponse,
    ClosedPositionsResponse,
    PriceReturns,
    PortfolioReturnsBatchRequest,
    PortfolioReturnsBatchResponse,
    PortfolioSubcategoriesResponse,
)
_RENDERER = PydanticTypeScriptRenderer(
    field_name=lambda model, name: property_name(
        model.model_fields[name].alias or name
    ),
    optional_field=lambda model, name: (
        model.__name__.endswith("Request")
        and not model.model_fields[name].is_required()
    ),
    contract_name="portfolio",
)


def render() -> str:
    blocks = [_HEADER, ""]
    for rendered_model in _RENDERER.render_models(_ROOT_MODELS):
        blocks.extend((rendered_model, ""))
    return "\n".join(blocks).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    check = parse_check_flag("Generate portfolio TypeScript contracts.", argv)
    return write_or_check(
        output=_OUT,
        relative_output=_OUT_REL,
        content=render(),
        check=check,
        label="portfolio contract",
        command=".venv/bin/python scripts/generate_portfolio_ts.py",
    )


if __name__ == "__main__":
    raise SystemExit(main())
