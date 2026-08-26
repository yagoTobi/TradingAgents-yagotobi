#!/usr/bin/env python3
"""Generate ``web/frontend/src/generated/roster.ts`` from ``tradingagents/roster.py``.

The web frontend must agree with the Python backend on the exact agent/team
roster: agents are matched across the SSE boundary by *exact* string, so a
hand-maintained TypeScript copy that silently drifts freezes the UI. Instead of
maintaining that copy by hand, this script renders the roster constants from
``tradingagents/roster.py`` into a generated TypeScript module.

Usage::

    python scripts/generate_roster_ts.py            # (re)write the .ts file
    python scripts/generate_roster_ts.py --check     # CI drift gate; exit 1 if stale

``tradingagents/roster.py`` is loaded standalone (``importlib`` from its file
path), so this script depends only on the standard library — no installed
``tradingagents`` package and no Node toolchain required.
"""

from __future__ import annotations

import importlib.util
from pathlib import Path
from types import ModuleType

from ts_codegen import parse_check_flag, property_name, quote_ts, write_or_check

_REPO_ROOT = Path(__file__).resolve().parent.parent
_ROSTER_PY = _REPO_ROOT / "tradingagents" / "roster.py"
_OUT_TS = _REPO_ROOT / "web" / "frontend" / "src" / "generated" / "roster.ts"
_OUT_REL = "web/frontend/src/generated/roster.ts"

_HEADER = "// GENERATED — DO NOT EDIT. Run: python scripts/generate_roster_ts.py"


def _load_roster() -> ModuleType:
    spec = importlib.util.spec_from_file_location("_roster_codegen", _ROSTER_PY)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"cannot load roster module from {_ROSTER_PY}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _arr(values: list[str]) -> str:
    return "[\n" + "".join(f"  {quote_ts(v)},\n" for v in values) + "]"


def _obj(mapping: dict[str, str]) -> str:
    return "{\n" + "".join(
        f"  {property_name(k)}: {quote_ts(v)},\n" for k, v in mapping.items()
    ) + "}"


def _obj_of_arrays(mapping: dict[str, list[str]]) -> str:
    body = "".join(
        f"  {property_name(k)}: [{', '.join(quote_ts(v) for v in vals)}],\n"
        for k, vals in mapping.items()
    )
    return "{\n" + body + "}"


def render() -> str:
    r = _load_roster()
    blocks = [
        _HEADER,
        "import type { ReportSectionKey } from '../types'",
        "",
        f"export const TEAM_ORDER = {_arr(list(r.TEAM_ORDER))}",
        "",
        f"export const ANALYST_AGENTS: Record<string, string> = {_obj(dict(r.ANALYST_AGENTS))}",
        "",
        f"export const FIXED_TEAMS: Record<string, string[]> = {_obj_of_arrays(dict(r.FIXED_TEAMS))}",
        "",
        f"export const SECTION_TITLES: Record<ReportSectionKey, string> = {_obj(dict(r.SECTION_TITLES))}",
    ]
    return "\n".join(blocks) + "\n"


def main(argv: list[str] | None = None) -> int:
    check = parse_check_flag("Generate the frontend roster module.", argv)
    return write_or_check(
        output=_OUT_TS,
        relative_output=_OUT_REL,
        content=render(),
        check=check,
        label="roster",
        command="python scripts/generate_roster_ts.py",
    )


if __name__ == "__main__":
    raise SystemExit(main())
