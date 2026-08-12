#!/usr/bin/env python3
"""Generate analysis event, progress, and report TypeScript contracts."""

from __future__ import annotations

import argparse
import types
from pathlib import Path
from typing import Annotated, Any, Literal, Union, get_args, get_origin, get_type_hints

from pydantic import BaseModel, JsonValue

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


def _quote(value: str) -> str:
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def _render(annotation: Any) -> str:
    origin, args = get_origin(annotation), get_args(annotation)
    if annotation is JsonValue:
        return "JsonValue"
    if origin is Annotated:
        return _render(args[0])
    if origin in (Union, types.UnionType):
        return " | ".join(dict.fromkeys(_render(arg) for arg in args))
    if origin is Literal:
        return " | ".join(_quote(v) if isinstance(v, str) else repr(v).lower() for v in args)
    if origin is list:
        return f"Array<{_render(args[0])}>"
    if origin is dict:
        return f"Record<{_render(args[0])}, {_render(args[1])}>"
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
    raise TypeError(f"unsupported analysis contract annotation: {annotation!r}")


def _dependencies(model: type[BaseModel]) -> list[type[BaseModel]]:
    found: list[type[BaseModel]] = []

    def visit(annotation: Any) -> None:
        origin = get_origin(annotation)
        if annotation is JsonValue:
            return
        if origin is Annotated:
            visit(get_args(annotation)[0])
        elif origin in (Union, types.UnionType, list, dict):
            for arg in get_args(annotation):
                visit(arg)
        elif (
            isinstance(annotation, type)
            and issubclass(annotation, BaseModel)
            and annotation is not model
            and annotation not in found
        ):
            found.append(annotation)

    for annotation in get_type_hints(model, include_extras=True).values():
        visit(annotation)
    return found


def _ordered() -> list[type[BaseModel]]:
    result: list[type[BaseModel]] = []

    def add(model: type[BaseModel]) -> None:
        if model in result:
            return
        for dependency in _dependencies(model):
            add(dependency)
        result.append(model)

    for model in _ROOT_MODELS:
        add(model)
    return result


def _render_model(model: type[BaseModel]) -> str:
    hints = get_type_hints(model, include_extras=True)
    lines = [f"export interface {model.__name__} {{"]
    for name, field in model.model_fields.items():
        optional = not field.is_required()
        lines.append(f"  {name}{'?' if optional else ''}: {_render(hints[name])}")
    lines.append("}")
    return "\n".join(lines)


def render() -> str:
    blocks = [
        "// GENERATED - DO NOT EDIT. Run: .venv/bin/python scripts/generate_analysis_ts.py",
        "",
        "export type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue }",
        "",
    ]
    for model in _ordered():
        blocks.extend((_render_model(model), ""))
    blocks.append("export type AnalysisEvent = " + " | ".join(model.__name__ for model in _EVENTS))
    return "\n".join(blocks).rstrip() + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args(argv)
    content = render()
    if args.check:
        if not _OUT.exists() or _OUT.read_text(encoding="utf-8") != content:
            print(f"analysis contract drift: {_REL} is stale")
            return 1
        print(f"{_REL} is up to date")
        return 0
    _OUT.parent.mkdir(parents=True, exist_ok=True)
    _OUT.write_text(content, encoding="utf-8")
    print(f"wrote {_REL}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
