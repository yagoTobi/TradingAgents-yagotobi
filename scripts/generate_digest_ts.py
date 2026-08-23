#!/usr/bin/env python3
"""Generate frontend digest API types from the canonical Pydantic models."""

from __future__ import annotations

import argparse
import types
from pathlib import Path
from typing import Annotated, Any, Literal, Union, get_args, get_origin, get_type_hints

from pydantic import BaseModel, JsonValue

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


def _quote(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _render_type(annotation: Any) -> str:
    origin = get_origin(annotation)
    args = get_args(annotation)
    if annotation is JsonValue:
        return "JsonValue"
    if origin is Annotated:
        return _render_type(args[0])
    if origin in (Union, types.UnionType):
        return " | ".join(dict.fromkeys(_render_type(arg) for arg in args))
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
    if isinstance(annotation, type) and issubclass(annotation, BaseModel):
        return annotation.__name__
    raise TypeError(f"unsupported digest contract annotation: {annotation!r}")


def _model_dependencies(model: type[BaseModel]) -> list[type[BaseModel]]:
    dependencies: list[type[BaseModel]] = []

    def visit(annotation: Any) -> None:
        origin = get_origin(annotation)
        if annotation is JsonValue:
            return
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

    def add(model: type[BaseModel]) -> None:
        if model in ordered:
            return
        for dependency in _model_dependencies(model):
            add(dependency)
        ordered.append(model)

    for root in _ROOT_MODELS:
        add(root)
    return ordered


def _render_model(model: type[BaseModel]) -> str:
    hints = get_type_hints(model, include_extras=True)
    lines = [f"export interface {model.__name__} {{"]
    for field_name, field in model.model_fields.items():
        external_name = field.alias or field_name
        lines.append(
            f"  {external_name}{'?' if not field.is_required() else ''}: "
            f"{_render_type(hints[field_name])}"
        )
    lines.append("}")
    return "\n".join(lines)


def render() -> str:
    blocks = [
        _HEADER,
        "",
        "export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue }",
        "",
    ]
    for model in _ordered_models():
        blocks.extend((_render_model(model), ""))
    return "\n".join(blocks).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Generate digest TypeScript contracts.")
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    content = render()
    if args.check:
        if not _OUT.exists() or _OUT.read_text(encoding="utf-8") != content:
            print(f"digest contract drift: {_OUT_REL} is stale")
            return 1
        print(f"{_OUT_REL} is up to date")
        return 0
    _OUT.parent.mkdir(parents=True, exist_ok=True)
    _OUT.write_text(content, encoding="utf-8")
    print(f"wrote {_OUT_REL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
