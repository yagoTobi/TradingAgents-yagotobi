"""Shared helpers for deterministic TypeScript contract generators."""

from __future__ import annotations

import argparse
import types
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Annotated, Any, Literal, Union, get_args, get_origin, get_type_hints

from pydantic import BaseModel, JsonValue

JSON_VALUE_DECLARATION = (
    "export type JsonValue = string | number | boolean | null | "
    "JsonValue[] | { [key: string]: JsonValue }"
)

FieldName = Callable[[type[BaseModel], str], str]
OptionalField = Callable[[type[BaseModel], str], bool]


def quote_ts(value: str) -> str:
    """Render a string as a single-quoted TypeScript literal."""
    return "'" + value.replace("\\", "\\\\").replace("'", "\\'") + "'"


def property_name(value: str) -> str:
    """Return a bare identifier when possible, otherwise a quoted key."""
    return value if value.isidentifier() else quote_ts(value)


def parse_check_flag(
    description: str, argv: list[str] | None = None
) -> bool:
    """Parse the common generator ``--check`` flag."""
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument(
        "--check",
        action="store_true",
        help="exit 1 when the committed generated file is stale",
    )
    return parser.parse_args(argv).check


def write_or_check(
    *,
    output: Path,
    relative_output: str,
    content: str,
    check: bool,
    label: str,
    command: str,
) -> int:
    """Write generated content or verify that the committed file is current."""
    if check:
        if not output.exists() or output.read_text(encoding="utf-8") != content:
            print(f"{label} drift: {relative_output} is stale; run: {command}")
            return 1
        print(f"{relative_output} is up to date")
        return 0

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(content, encoding="utf-8")
    print(f"wrote {relative_output}")
    return 0


class PydanticTypeScriptRenderer:
    """Render a dependency-ordered set of Pydantic models as TS interfaces."""

    def __init__(
        self,
        *,
        field_name: FieldName | None = None,
        optional_field: OptionalField | None = None,
        allow_json_value: bool = False,
        contract_name: str,
    ) -> None:
        self._field_name = field_name or (lambda _model, name: name)
        self._optional_field = optional_field or (
            lambda model, name: not model.model_fields[name].is_required()
        )
        self._allow_json_value = allow_json_value
        self._contract_name = contract_name

    def render_models(self, roots: Iterable[type[BaseModel]]) -> list[str]:
        """Render root models after their transitive model dependencies."""
        return [self._render_model(model) for model in self._ordered_models(roots)]

    def _render_type(self, annotation: Any) -> str:
        origin, args = get_origin(annotation), get_args(annotation)
        if annotation is JsonValue and self._allow_json_value:
            return "JsonValue"
        if origin is Annotated:
            return self._render_type(args[0])
        if origin in (Union, types.UnionType):
            return " | ".join(
                dict.fromkeys(self._render_type(argument) for argument in args)
            )
        if origin is Literal:
            return " | ".join(
                quote_ts(value) if isinstance(value, str) else repr(value).lower()
                for value in args
            )
        if origin is list:
            return f"Array<{self._render_type(args[0])}>"
        if origin is dict:
            return (
                f"Record<{self._render_type(args[0])}, "
                f"{self._render_type(args[1])}>"
            )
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
        raise TypeError(
            f"unsupported {self._contract_name} contract annotation: {annotation!r}"
        )

    def _dependencies(self, model: type[BaseModel]) -> list[type[BaseModel]]:
        dependencies: list[type[BaseModel]] = []

        def visit(annotation: Any) -> None:
            origin = get_origin(annotation)
            if annotation is JsonValue and self._allow_json_value:
                return
            if origin is Annotated:
                visit(get_args(annotation)[0])
                return
            if origin in (Union, types.UnionType, list, dict):
                for argument in get_args(annotation):
                    visit(argument)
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

    def _ordered_models(
        self, roots: Iterable[type[BaseModel]]
    ) -> list[type[BaseModel]]:
        ordered: list[type[BaseModel]] = []
        visiting: set[type[BaseModel]] = set()

        def add(model: type[BaseModel]) -> None:
            if model in ordered:
                return
            if model in visiting:
                raise RuntimeError(
                    f"cyclic {self._contract_name} contract dependency at "
                    f"{model.__name__}"
                )
            visiting.add(model)
            for dependency in self._dependencies(model):
                add(dependency)
            visiting.remove(model)
            ordered.append(model)

        for root in roots:
            add(root)
        return ordered

    def _render_model(self, model: type[BaseModel]) -> str:
        hints = get_type_hints(model, include_extras=True)
        lines = [f"export interface {model.__name__} {{"]
        for field_name in model.model_fields:
            external_name = self._field_name(model, field_name)
            optional = self._optional_field(model, field_name)
            lines.append(
                f"  {external_name}{'?' if optional else ''}: "
                f"{self._render_type(hints[field_name])}"
            )
        lines.append("}")
        return "\n".join(lines)
