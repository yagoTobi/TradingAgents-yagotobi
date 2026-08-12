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

import argparse
import types
from pathlib import Path
from typing import Annotated, Any, Literal, Union, get_args, get_origin, get_type_hints

from pydantic import BaseModel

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


def _quote(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _property_name(value: str) -> str:
    return value if value.isidentifier() else _quote(value)


def _render_type(annotation: Any) -> str:
    origin = get_origin(annotation)
    args = get_args(annotation)

    if origin is Annotated:
        return _render_type(args[0])
    if origin in (Union, types.UnionType):
        rendered = []
        for arg in args:
            value = _render_type(arg)
            if value not in rendered:
                rendered.append(value)
        return " | ".join(rendered)
    if origin is Literal:
        return " | ".join(_quote(v) if isinstance(v, str) else repr(v).lower() for v in args)
    if origin is list:
        return f"Array<{_render_type(args[0])}>"
    if origin is dict:
        return f"Record<{_render_type(args[0])}, {_render_type(args[1])}>"

    if annotation is str:
        return "string"
    if annotation in (int, float):
        return "number"
    if annotation is bool:
        return "boolean"
    if annotation in (None, type(None)):
        return "null"
    if annotation is Any:
        raise TypeError("Any is not allowed in generated portfolio contracts")
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation.__name__
    raise TypeError(f"unsupported portfolio contract annotation: {annotation!r}")


def _model_dependencies(model: type[BaseModel]) -> list[type[BaseModel]]:
    dependencies: list[type[BaseModel]] = []

    def visit(annotation: Any) -> None:
        origin = get_origin(annotation)
        if origin is Annotated:
            visit(get_args(annotation)[0])
            return
        if origin in (Union, types.UnionType, list, dict):
            for arg in get_args(annotation):
                visit(arg)
            return
        if (
            isinstance(annotation, type)
            and issubclass(annotation, BaseModel)
            and annotation is not model
            and annotation not in dependencies
        ):
            dependencies.append(annotation)

    for annotation in get_type_hints(model, include_extras=True).values():
        visit(annotation)
    return dependencies


def _ordered_models() -> list[type[BaseModel]]:
    ordered: list[type[BaseModel]] = []
    visiting: set[type[BaseModel]] = set()

    def add(model: type[BaseModel]) -> None:
        if model in ordered:
            return
        if model in visiting:
            raise RuntimeError(f"cyclic portfolio contract dependency at {model.__name__}")
        visiting.add(model)
        for dependency in _model_dependencies(model):
            add(dependency)
        visiting.remove(model)
        ordered.append(model)

    for root in _ROOT_MODELS:
        add(root)
    return ordered


def _render_model(model: type[BaseModel]) -> str:
    hints = get_type_hints(model, include_extras=True)
    lines = [f"export interface {model.__name__} {{"]
    for field_name, field in model.model_fields.items():
        external_name = field.alias or field_name
        optional = model.__name__.endswith("Request") and not field.is_required()
        lines.append(
            f"  {_property_name(external_name)}{'?' if optional else ''}: "
            f"{_render_type(hints[field_name])}"
        )
    lines.append("}")
    return "\n".join(lines)


def render() -> str:
    blocks = [_HEADER, ""]
    for model in _ordered_models():
        blocks.extend((_render_model(model), ""))
    return "\n".join(blocks).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate portfolio TypeScript contracts.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 when the committed TypeScript contract is stale",
    )
    args = parser.parse_args(argv)
    content = render()

    if args.check:
        if not _OUT.exists() or _OUT.read_text(encoding="utf-8") != content:
            print(
                f"portfolio contract drift: {_OUT_REL} is stale; "
                "run: .venv/bin/python scripts/generate_portfolio_ts.py"
            )
            return 1
        print(f"{_OUT_REL} is up to date")
        return 0

    _OUT.parent.mkdir(parents=True, exist_ok=True)
    _OUT.write_text(content, encoding="utf-8")
    print(f"wrote {_OUT_REL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
